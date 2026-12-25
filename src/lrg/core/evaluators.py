"""One deterministic scorer per output family. No model ever judges another."""

import importlib.util
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, time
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


# day first, as in Vietnamese
DATE = re.compile(
    r"(?P<y>\d{4})-(?P<m>\d\d?)-(?P<d>\d\d?)"
    r"|(?P<d2>\d\d?)(?P<sep>[/-])(?P<m2>\d\d?)(?P=sep)(?P<y2>\d{4})"
    r"|(?:ngày )?(?P<d3>\d\d?) tháng (?P<m3>\d\d?) năm (?P<y3>\d{4})"
)
# shortcut: no time zones and no "sáng"/"chiều"; add them when a contract needs them
TIME = re.compile(
    r"(?P<h>\d\d?)(?:(?::(?=\d)| ?h ?| ?giờ ?)(?:(?P<m>\d\d)(?: ?phút)?(?::(?P<s>\d\d))?)?)?(?: ?(?P<half>[ap]m))?"
)


def _date(found):
    y, m, d = (next(filter(None, found.group(k, f"{k}2", f"{k}3"))) for k in "ymd")
    return date(int(y), int(m), int(d)).isoformat()


def _time(text):
    found = TIME.fullmatch(text)
    if not found or found[0].isdecimal():  # a bare number is not a time
        return None
    hour, half = int(found["h"]), found["half"]
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + 12 * (half == "pm")
    return time(hour, int(found["m"] or 0), int(found["s"] or 0)).isoformat()


def _when(text, kinds):
    """The ISO form of a string that is wholly a date, a time or both; otherwise the string itself."""
    try:
        if "time" in kinds and (clock := _time(text)):
            return clock
        if "date" in kinds and (found := DATE.match(text)):
            rest = text[found.end() :]
            if not rest:
                return _date(found)
            if "time" in kinds and rest[0] in "t " and (clock := _time(rest[1:])):
                return f"{_date(found)}T{clock}"
    except ValueError:  # 31/2, 25:00
        pass
    return text


def _canon(value, options):
    """Comparable form of a JSON value: strings normalised, key order ignored, true is not 1, [] is not {}."""
    if isinstance(value, str):
        return _when(normalize(value), options.get("normalize", ()))
    if isinstance(value, bool):
        return (bool, value)
    if isinstance(value, list):
        items = (_canon(v, options) for v in value)
        return ("unordered", frozenset(Counter(items).items())) if options.get("unordered") else tuple(items)
    if isinstance(value, dict):
        return frozenset((k, _canon(v, options)) for k, v in value.items())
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


SCALE = {"k": 3, "nghìn": 3, "ngàn": 3, "triệu": 6, "tr": 6, "tỷ": 9, "tỉ": 9}
# unit -> what may follow the number, and the power of ten it stands for
# shortcut: one scale word per value, so "1 triệu 500 nghìn" is not read; extend if a contract needs it
UNITS = {
    "percent": (re.compile(r"(?:%|phần trăm)?$"), {}),
    "vnd": (re.compile(rf"(?:(?:\b|(?<=\d))({'|'.join(SCALE)}))?\s*(?:đồng|vnđ|vnd|đ|₫)?$"), SCALE),
}
MAX_DIGITS = 1000  # far above any real number; Decimal overflows on a megabyte of digits


def _amount(value, number_format, unit):
    """_decimal of a value that may carry the unit: "5%", "1,5 triệu đồng"."""
    if not unit:
        return _decimal(value, number_format)
    if not isinstance(value, str):
        return _decimal(value, None)
    text = normalize(value)
    if len(text) > MAX_DIGITS:
        return None
    suffix, scale = UNITS[unit]
    found = suffix.search(text)
    assert found  # every part of the suffix is optional
    number = _decimal(text[: found.start()], number_format or "vi")
    return None if number is None else number.scaleb(scale.get(found[1], 0) if scale else 0)


def _decimal(value, number_format):
    """Exact, so that long ids do not collapse and a tolerance needs no slack for rounding."""
    text = str(value).strip()
    if len(text) > MAX_DIGITS:
        return None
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
    accepted = expected if isinstance(expected, list) else [expected]
    return Score(row.id, {"match": float(any(_equal(output, e, o) for e in accepted))})


def _equal(output, expected, o):
    numeric = o.keys() & {"number_format", "tolerance", "unit"} or isinstance(expected, (int, float))
    a, b = (_amount(v, o.get("number_format"), o.get("unit")) if numeric else None for v in (output, expected))
    if a is None or b is None:
        return normalize(output) == normalize(str(expected))
    return abs(a - b) <= Decimal(str(o.get("tolerance", 0)))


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


def _pairs(mapping, options):
    return Counter((k, _canon(v, options)) for k, vs in mapping.items() for v in (vs if isinstance(vs, list) else [vs]))


def _at(value, path):
    """The value at a dotted path as a 1-tuple, or () when there is none."""
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            return ()
        value = value[key]
    return (value,)


def _structured(row, contract):
    expected = _expected(row)
    if not isinstance(expected, dict):
        raise ValueError(f"row {row.id}: expected phải là object")
    names = {k: f"{k}_f1" if isinstance(v, dict) else k for k, v in expected.items()}
    found = {path: _at(expected, path) for path in contract.options.get("fields", ())}
    if absent := [path for path, value in found.items() if not value]:  # a typo would otherwise score 1
        raise ValueError(f"row {row.id}: expected không có {', '.join(absent)}")
    fields = {path: value[0] for path, value in found.items() if value}
    metrics = ["valid", *names.values(), *fields]
    if row.error:
        return _error(row, metrics)
    got, reason = _load(row.output)
    problems = [reason] if reason else []
    if got is not None:
        required = contract.options.get("required", list(expected))
        problems += [f"missing:{k}" for k in required if k not in got]
        problems += [f"extra:{k}" for k in got if k not in expected and k not in required]
        problems += [f"type:{k}" for k, v in expected.items() if k in got and not _same_shape(v, got[k])]
    if problems or got is None:
        return Score(row.id, dict.fromkeys(metrics, 0.0), True, tuple(problems))
    values = {"valid": 1.0}
    for key, want in expected.items():
        if isinstance(want, dict):
            a, b = _pairs(want, contract.options), _pairs(got.get(key, {}), contract.options)
            values[names[key]] = f1((a & b).total(), a.total() + b.total())
        else:
            values[names[key]] = float(key in got and _same(got[key], want, contract.options))
    for path, want in fields.items():
        values[path] = float(any(_same(v, want, contract.options) for v in _at(got, path)))
    return Score(row.id, values)


def _same(got, want, options):
    return _canon(got, options) == _canon(want, options)


def _call(call):
    """(name, arguments) from an OpenAI or a flat tool call, or None when it cannot be read."""
    call = call.get("function", call)
    if not isinstance(call, dict) or not isinstance(call.get("name"), str):
        return None
    arguments = call.get("arguments", {})
    if isinstance(arguments, str):
        arguments, _ = _load(arguments)
    return (call["name"], arguments) if isinstance(arguments, dict) else None


def _wanted(call):
    if not isinstance(call, dict) or not isinstance(call.get("name"), str):
        return False
    arguments = call.get("arguments")
    return isinstance(arguments, dict) and all(isinstance(v, list) for v in arguments.values())


def _right(arguments, wanted, options):
    return set(arguments) <= set(wanted) and all(
        any(_same(arguments[k], a, options) for a in accepted) if k in arguments else "" in accepted
        for k, accepted in wanted.items()
    )


def _all_matched(calls, wanted, options):
    """Whether parallel calls pair off with the wanted ones in any order (augmenting paths)."""
    fits = [
        [i for i, w in enumerate(wanted) if w["name"] == n and _right(a, w["arguments"], options)] for n, a in calls
    ]
    taken = {}

    def place(call, seen):
        for i in fits[call]:
            if i not in seen:
                seen.add(i)
                if i not in taken or place(taken[i], seen):
                    taken[i] = call
                    return True
        return False

    return all(place(call, set()) for call in range(len(calls)))


def _no_call(row):
    """The right answer is a reply in words. A call, or no finished reply at all, is wrong."""
    if row.tool_calls:
        reason, hard = ("extra_call", False) if all(map(_call, row.tool_calls)) else ("bad_call", True)
    elif row.finish_reason != "stop" or not row.output.strip():
        reason, hard = "bad_call" if row.finish_reason == "unparsed" else "no_answer", True
    else:
        return Score(row.id, {"call": 1.0, "call_name": 1.0})
    return Score(row.id, {"call": 0.0, "call_name": 0.0}, hard, (reason,))


def _tool_call(row, contract):
    """expected: {"name": ..., "arguments": {parameter: [accepted values]}}; "" accepted = may be omitted.
    A list of those = parallel calls, in any order; [] = the model must not call a tool."""
    values = {"call": 0.0, "call_name": 0.0}
    if row.error:
        return _error(row, values)
    if row.expected == []:
        return _no_call(row)
    expected = _expected(row)
    wanted = expected if isinstance(expected, list) else [expected]
    if not all(map(_wanted, wanted)):
        raise ValueError(f"row {row.id}: expected phải là {{name, arguments: {{tham số: [giá trị]}}}} hoặc danh sách")
    calls = [c for c in map(_call, row.tool_calls) if c]
    if not calls or len(calls) < len(row.tool_calls):
        return Score(row.id, values, True, ("bad_call" if calls else "no_call",))
    if len(calls) != len(wanted):
        return Score(row.id, values, reasons=("extra_call" if len(calls) > len(wanted) else "missing_call",))
    if Counter(name for name, _ in calls) != Counter(w["name"] for w in wanted):
        return Score(row.id, values, reasons=("wrong_name",))
    right = _all_matched(calls, wanted, contract.options)
    return Score(row.id, {"call": float(right), "call_name": 1.0}, reasons=() if right else ("wrong_arguments",))


# short_text


# whole answers that mean "the passage does not say"
NO_ANSWER = {"không có", "không có thông tin", "không có đáp án", "no answer"}


def _short_text(row, contract):
    if row.error:
        return _error(row, ["f1"])
    if row.expected == []:
        said = " ".join(re.findall(r"\w+", normalize(row.output)))
        return Score(row.id, {"f1": float(said in NO_ANSWER)})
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
    spaced = " ".join(words)
    if not all(_says(spaced, term) for term in options.get("required_terms", ())):
        yield "missing_term"
    if any(_says(spaced, phrase) for phrase in options.get("banned_phrases", ())):
        yield "banned_phrase"


def _says(text, phrase):
    """Whole words only, so banning "ngu" leaves "nguyên" alone. Both sides have single spaces."""
    return re.search(rf"(?<!\w){re.escape(' '.join(normalize(phrase).split()))}(?!\w)", text) is not None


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
