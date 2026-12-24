"""One deterministic scorer per output family. No model ever judges another."""

import importlib.util
import re
import sys
import unicodedata
from collections import Counter
from decimal import Decimal
from functools import cache
from pathlib import Path

from lrg.core.config import ConfigError
from lrg.core.text import DuplicateKey, chrf, f1, loads, normalize, token_f1
from lrg.core.types import Contract, Row, Score


def evaluate(row: Row, contract: Contract) -> Score:
    family = {
        "exact": _exact,
        "structured": _tool_call if contract.options.get("mode") == "tool_call" else _structured,
        "short_text": _short_text,
        "free_text": _free_text,
        "custom": _custom,
    }[contract.family]
    score = family(row, contract)
    if missing := [m for m in contract.primary if m not in score.values]:
        raise ConfigError(f"row {row.id}: không có chỉ số {', '.join(missing)}, chỉ có {', '.join(score.values)}")
    return score


def _error(row, names):
    return Score(row.id, dict.fromkeys(names, 0.0), True, ("error",))


def _expected(row):
    if row.expected is None or row.expected == []:
        raise ValueError(f"row {row.id}: thiếu expected")
    return row.expected


def _canon(value):
    """Comparable form of a JSON value: strings normalised, key order ignored, true is not 1, [] is not {}."""
    if isinstance(value, str):
        return normalize(value)
    if isinstance(value, bool):
        return (bool, value)
    if isinstance(value, list):
        return tuple(map(_canon, value))
    if isinstance(value, dict):
        return frozenset((k, _canon(v)) for k, v in value.items())
    return value


def _load(text):
    """(object, None), or (None, reason) when the text is not exactly one JSON object with unique keys."""
    try:
        d = loads(text)
    except DuplicateKey:
        return None, "duplicate_key"
    except ValueError:
        return None, "not_json"
    return (d, None) if isinstance(d, dict) else (None, "not_object")


# exact

GROUPED = {  # thousands must come in groups of three, so "1.5" is never read as 15 in Vietnamese
    "vi": (r"[+-]?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?", ".", ","),
    "en": (r"[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?", ",", "."),
}


PLAIN = r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d{1,3})?"  # no nan, inf, 1_000 or exponents that overflow


def _decimal(value, number_format):
    """Exact, so that long ids do not collapse and a tolerance needs no slack for rounding."""
    text = str(value).strip()
    if number_format and isinstance(value, str):
        shape, thousands, point = GROUPED[number_format]
        if not re.fullmatch(shape, text):
            return None
        text = text.replace(thousands, "").replace(point, ".")
    return Decimal(text) if re.fullmatch(PLAIN, text) else None


def _exact(row, contract):
    if row.error:
        return _error(row, ["match"])
    expected, output, o = _expected(row), row.output, contract.options
    if "pattern" in o:
        # the last match: a model states its answer after any reasoning
        found = list(re.finditer(o["pattern"], output))
        if not found:
            return Score(row.id, {"match": 0.0}, reasons=("no_match",))
        output = found[-1].group(1 if found[-1].re.groups else 0) or ""
    numeric = "number_format" in o or "tolerance" in o or isinstance(expected, (int, float))
    a, b = (_decimal(v, o.get("number_format")) if numeric else None for v in (output, expected))
    if a is None or b is None:
        match = normalize(output) == normalize(str(expected))
    else:
        match = abs(a - b) <= Decimal(str(o.get("tolerance", 0)))
    return Score(row.id, {"match": float(match)})


# structured


def _strings(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _same_shape(want, got):
    if isinstance(want, dict):
        # maps of string lists (slots) must stay maps of string lists, as in Phase 0
        lists = all(_strings(v) for v in want.values())
        return isinstance(got, dict) and (not lists or all(_strings(v) for v in got.values()))
    if isinstance(want, str):
        return isinstance(got, str)
    return True


def _pairs(mapping):
    return Counter((k, _canon(v)) for k, vs in mapping.items() for v in (vs if isinstance(vs, list) else [vs]))


def _structured(row, contract):
    expected = _expected(row)
    if not isinstance(expected, dict):
        raise ValueError(f"row {row.id}: expected phải là object")
    names = {k: f"{k}_f1" if isinstance(v, dict) else k for k, v in expected.items()}
    if row.error:
        return _error(row, ["valid", *names.values()])
    got, reason = _load(row.output)
    problems = [reason] if reason else []
    if got is not None:
        required = contract.options.get("required", list(expected))
        problems += [f"missing:{k}" for k in required if k not in got]
        problems += [f"extra:{k}" for k in got if k not in expected and k not in required]
        problems += [f"type:{k}" for k, v in expected.items() if k in got and not _same_shape(v, got[k])]
    if problems or got is None:
        return Score(row.id, dict.fromkeys(["valid", *names.values()], 0.0), True, tuple(problems))
    values = {"valid": 1.0}
    for key, want in expected.items():
        if isinstance(want, dict):
            a, b = _pairs(want), _pairs(got.get(key, {}))
            values[names[key]] = f1((a & b).total(), a.total() + b.total())
        else:
            values[names[key]] = float(key in got and _canon(got[key]) == _canon(want))
    return Score(row.id, values)


def _call(call):
    """(name, arguments) from an OpenAI or a flat tool call, or None when it cannot be read."""
    call = call.get("function", call)
    if not isinstance(call, dict) or not isinstance(call.get("name"), str):
        return None
    arguments = call.get("arguments", {})
    if isinstance(arguments, str):
        arguments, _ = _load(arguments)
    return (call["name"], arguments) if isinstance(arguments, dict) else None


def _tool_call(row, contract):
    """expected: {"name": ..., "arguments": {parameter: [accepted values]}}; "" accepted = may be omitted."""
    values = {"call": 0.0, "call_name": 0.0}
    if row.error:
        return _error(row, values)
    expected = _expected(row)
    wanted = expected.get("arguments") if isinstance(expected, dict) else None
    named = isinstance(expected, dict) and isinstance(expected.get("name"), str)
    if not named or not isinstance(wanted, dict) or not all(isinstance(v, list) for v in wanted.values()):
        raise ValueError(f"row {row.id}: expected phải là {{name, arguments: {{tham số: [giá trị]}}}}")
    calls = [c for c in map(_call, row.tool_calls) if c]
    if not calls or len(calls) < len(row.tool_calls):
        return Score(row.id, values, True, ("bad_call" if calls else "no_call",))
    # shortcut: one expected call per row; parallel calls need a list in expected
    if len(calls) > 1:
        return Score(row.id, values, reasons=("extra_call",))
    name, arguments = calls[0]
    if name != expected.get("name"):
        return Score(row.id, values, reasons=("wrong_name",))
    right = set(arguments) <= set(wanted) and all(
        _canon(arguments[k]) in map(_canon, accepted) if k in arguments else "" in accepted
        for k, accepted in wanted.items()
    )
    return Score(row.id, {"call": float(right), "call_name": 1.0}, reasons=() if right else ("wrong_arguments",))


# short_text


def _short_text(row, contract):
    if row.error:
        return _error(row, ["f1"])
    expected = _expected(row)
    answers = expected if isinstance(expected, list) else [expected]
    return Score(row.id, {"f1": max(token_f1(row.output, str(a)) for a in answers)})


# free_text

VIETNAMESE = {"đ"} | {
    unicodedata.normalize("NFC", base + tone)
    for base in "aăâeêioôơuưy"
    for tone in ("", "\u0300", "\u0309", "\u0303", "\u0301", "\u0323")
} - set("aeiouy")
REFUSAL = ("xin lỗi", "tôi không thể", "mình không thể", "i cannot", "i can't", "i'm sorry")


def _numbers(text):
    # shortcut: digits only and a three-digit group counts as thousands; revisit with a second language
    return {re.sub(r"[.,](?=\d{3}(?!\d))", "", n).replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)*", text)}


def _violations(row, options):
    text = normalize(row.output)
    words = text.split()
    if all(unicodedata.category(c)[0] in "CZ" for c in text):  # nothing visible, zero-width characters included
        yield "empty"
    if row.finish_reason == "length":
        yield "truncated"
    if any(n >= 5 for n in Counter(zip(words, words[1:], words[2:], words[3:], strict=False)).values()):
        yield "repetition"
    # shortcut: share of Vietnamese letters, not language detection; add a rule per new language
    if options.get("language") == "vi" and len(text) >= 40 and sum(c in VIETNAMESE for c in text) < 0.02 * len(text):
        yield "wrong_language"
    if options.get("check_numbers") and _numbers(row.output) - _numbers(row.input):
        yield "new_number"


def _free_text(row, contract):
    references = row.expected if isinstance(row.expected, list) else [row.expected]
    references = [str(r) for r in references if r not in (None, "")]
    if row.error:
        return _error(row, ["ok", "chrf"] if references else ["ok"])
    violations = tuple(_violations(row, contract.options))
    values = {"ok": float(not violations)}
    if references:
        values["chrf"] = max(chrf(row.output, r) for r in references)
    refused = normalize(row.output).startswith(REFUSAL)
    return Score(row.id, values, bool(violations), violations + (("warn:refusal",) if refused else ()))


# custom


@cache
def _function(path, name):
    spec = importlib.util.spec_from_file_location(f"lrg_custom_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ConfigError(f"không nạp được {path}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except (Exception, SystemExit) as e:  # an exit code of 0 here would read as PROMOTE
        raise ConfigError(f"không nạp được {path}: {e!r}") from e
    function = getattr(module, name, None)
    if not callable(function):
        raise ConfigError(f"{path} không có hàm {name}")
    return function


def _custom(row, contract):
    if row.error:
        return _error(row, contract.primary)
    if sys.platform == "emscripten":
        raise ConfigError("hàm chấm tự viết chỉ chạy qua CLI, không chạy trong trình duyệt")
    file, _, name = str(contract.options.get("function", "")).rpartition(":")
    path = Path(file).resolve()
    if not path.is_relative_to(Path.cwd().resolve()) or not path.is_file():
        raise ConfigError(f"options.function phải là file trong thư mục đang chạy: {file}")
    function = _function(path, name)
    try:
        values = function(row)
    except (Exception, SystemExit) as e:
        raise ConfigError(f"row {row.id}: hàm chấm lỗi: {e!r}") from e
    if not isinstance(values, dict):
        raise ConfigError("hàm chấm phải trả dict")
    for key, value in values.items():
        if not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ConfigError(f"hàm chấm: {key} = {value!r} không nằm trong [0, 1]")
    return Score(row.id, {k: float(v) for k, v in values.items()})
