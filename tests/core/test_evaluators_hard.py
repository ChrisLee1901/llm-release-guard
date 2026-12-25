"""Task 8.2: nested fields, unordered lists, dates, parallel and absent tool calls, units, no answer, terms."""

import json
import random
import time

import pytest

from lrg.core.config import ConfigError, parse_contract
from lrg.core.evaluators import evaluate
from lrg.core.gate import decide
from lrg.core.types import Contract, Row


def contract(family, *primary, **options):
    return Contract("c", family, 0.05, 0.05, 100, primary, (), None, None, options, None)


def score(c, output, expected=None, **kw):
    return evaluate(Row("1", "", output, expected, **kw), c)


def js(value):
    return json.dumps(value, ensure_ascii=False)


@pytest.mark.parametrize(
    "got, city",
    [
        ({"address": {"city": "huế"}}, 1),
        ({"address": {"city": "Hà Nội"}}, 0),
        ({"address": {}}, 0),
        ({"address": 1}, 0),
    ],
)
def test_nested_field(got, city):
    c = contract("structured", "address.city", fields=["address.city"])
    assert score(c, js(got), {"address": {"city": "Huế", "zip": "1"}}).values["address.city"] == city


def test_nested_field_on_broken_rows_and_bad_data():
    c = contract("structured", "address.city", fields=["address.city"])
    assert score(c, "x", {"address": {"city": "Huế"}}).values["address.city"] == 0
    assert score(c, "", {"address": {"city": "Huế"}}, error="timeout").values["address.city"] == 0
    with pytest.raises(ValueError, match="address.city"):  # a typo must not score 1 on every row
        score(c, "{}", {"address": {"town": "Huế"}})


@pytest.mark.parametrize("got, right", [(["b", "a"], 1), (["a"], 0), (["a", "b", "b"], 0)])
def test_unordered_lists(got, right):
    expected = {"tags": ["a", "b"]}
    c = contract("structured", "tags", unordered=True)
    assert score(c, js({"tags": got}), expected).values["tags"] == right
    assert score(contract("structured", "tags"), js({"tags": ["b", "a"]}), expected).values["tags"] == 0  # opt-in


def test_unordered_keeps_lists_apart_from_objects():
    assert score(contract("structured", "a", unordered=True), '{"a": {}}', {"a": []}).values["a"] == 0


@pytest.mark.parametrize(
    "want, got, right",
    [
        ("2026-01-05", "5/1/2026", 1),
        ("2026-01-05", "ngày 5 tháng 1 năm 2026", 1),
        ("2026-01-05", "1/5/2026", 0),  # day first
        ("2026-02-31", "31/2/2026", 0),  # not a date: compared as text
        ("09:30", "9h30", 1),
        ("09:00", "9 giờ", 1),
        ("21:00", "9 PM", 1),
        ("09:30", "9h31", 0),
        ("2026-01-05T09:00:00", "5/1/2026 9:00", 1),
        ("2026-01-05T09:00:00", "5/1/2026 10:00", 0),
        ("9", "09:00", 0),  # a bare number is not a time
    ],
)
def test_normalize_dates_and_times(want, got, right):
    c = contract("structured", "when", normalize=["date", "time"])
    assert score(c, js({"when": got}), {"when": want}).values["when"] == right


def test_normalize_is_opt_in_and_reaches_slots_and_arguments():
    assert score(contract("structured", "when"), '{"when": "9h"}', {"when": "09:00"}).values["when"] == 0
    slots = contract("structured", "slots_f1", normalize=["time"])
    assert score(slots, js({"slots": {"time": ["9h"]}}), {"slots": {"time": ["09:00"]}}).values["slots_f1"] == 1
    tool = contract("structured", "call", mode="tool_call", normalize=["time"])
    call = ({"name": "f", "arguments": {"at": "9h"}},)
    assert score(tool, "", {"name": "f", "arguments": {"at": ["09:00"]}}, tool_calls=call).values["call"] == 1


TOOL = contract("structured", "call", mode="tool_call")
TWO = [{"name": "w", "arguments": {"city": ["Huế", "Hue"]}}, {"name": "w", "arguments": {"city": ["Huế"]}}]


def calls(*cities, name="w"):
    return tuple({"name": name, "arguments": {"city": c}} for c in cities)


@pytest.mark.parametrize(
    "got, call, name, reason",
    [
        # the first call fits both wanted ones, so a greedy match would fail
        (calls("Huế", "Hue"), 1, 1, ()),
        (calls("Hue", "Huế"), 1, 1, ()),
        (calls("Hue", "Hue"), 0, 1, ("wrong_arguments",)),
        (calls("Huế"), 0, 0, ("missing_call",)),
        (calls("Huế", "Hue", "Huế"), 0, 0, ("extra_call",)),
        (calls("Huế", "Hue", name="x"), 0, 0, ("wrong_name",)),
    ],
)
def test_several_tool_calls(got, call, name, reason):
    s = score(TOOL, "", TWO, tool_calls=got)
    assert (s.values["call"], s.values["call_name"], s.reasons, s.hard_fail) == (call, name, reason, False)


@pytest.mark.parametrize(
    "output, kw, right, reason, hard",
    [
        ("Chào bạn.", {}, 1, (), False),
        ("", {"tool_calls": calls("Huế")}, 0, ("extra_call",), False),
        ("", {"tool_calls": ({"name": 1},)}, 0, ("bad_call",), True),
        ("", {"finish_reason": "unparsed"}, 0, ("bad_call",), True),  # llama-server could not parse the call
        ("", {}, 0, ("no_answer",), True),
        ("Để tôi", {"finish_reason": "length"}, 0, ("no_answer",), True),
    ],
)
def test_no_tool_call_wanted(output, kw, right, reason, hard):
    s = score(TOOL, output, [], **kw)
    assert s.values == {"call": right, "call_name": right} and s.reasons == reason and s.hard_fail == hard


@pytest.mark.parametrize(
    "output, expected, options, match",
    [
        ("b", ["a", "b"], {}, 1),
        ("c", ["a", "b"], {}, 0),
        ("2,0", [1, 2], {"number_format": "vi"}, 1),
        ("5%", "5", {"unit": "percent"}, 1),
        ("5,5 phần trăm", "5,5%", {"unit": "percent"}, 1),
        ("0,05", "5%", {"unit": "percent"}, 0),
        ("5 đ", "5%", {"unit": "percent"}, 0),
        ("1.500.000 đ", 1500000, {"unit": "vnd"}, 1),
        ("1,5 triệu đồng", "1500000 VND", {"unit": "vnd"}, 1),
        ("200k", "200.000₫", {"unit": "vnd"}, 1),
        ("2 tỷ", 2_000_000_000, {"unit": "vnd"}, 1),
        ("1,5 tỷ", 1_500_000, {"unit": "vnd"}, 0),
        ("5 USD", 5, {"unit": "vnd"}, 0),
    ],
)
def test_exact_labels_and_units(output, expected, options, match):
    assert score(contract("exact", "match", **options), output, expected).values["match"] == match


@pytest.mark.parametrize(
    "output, right",
    [("Không có.", 1), ("  không có thông tin ", 1), ("Không có ai ngoài Lan.", 0), ("Lan", 0), ("", 0)],
)
def test_short_text_without_an_answer(output, right):
    assert score(contract("short_text", "f1"), output, []).values["f1"] == right


TERMS = contract("free_text", "ok", required_terms=["bảo hành"], banned_phrases=["cam kết lãi", "ngu"])


@pytest.mark.parametrize(
    "output, reasons",
    [
        ("Bảo  hành 12 tháng, nguyên hộp.", ()),
        ("Đổi trả 7 ngày.", ("missing_term",)),
        ("Bảo hành, CAM KẾT\nlãi 20%.", ("banned_phrase",)),
    ],
)
def test_free_text_terms(output, reasons):
    s = score(TERMS, output)
    assert s.reasons == reasons and s.values["ok"] == (not reasons) and s.hard_fail == bool(reasons)


@pytest.mark.parametrize("tokens, decision", [(12, "PROMOTE"), (30, "ROLLBACK")])
def test_free_text_length_against_stable_is_tokens_ratio(tokens, decision):
    c = Contract("c", "free_text", 0.1, 0.05, 100, ("ok",), (), None, 1.5, {}, None)

    def side(n):
        return [Row(str(i), "q", "Trời mưa.", completion_tokens=n) for i in range(100)]

    verdict = decide(c, list(zip(side(10), side(tokens), strict=True)), stable_id="s", candidate_id="c")
    assert verdict.decision == decision


def test_new_options_are_checked():
    def parse(family, options):
        return parse_contract(f'name = "n"\nfamily = "{family}"\nprimary = ["m"]\n[options]\n{options}\n')

    parse("structured", 'unordered = true\nnormalize = ["date", "time"]\nfields = ["a.b"]')
    parse("exact", 'unit = "vnd"')
    parse("free_text", 'required_terms = ["a"]\nbanned_phrases = ["b"]')
    for family, bad in [
        ("structured", "unordered = 1"),
        ("structured", 'normalize = ["dates"]'),
        ("structured", 'normalize = "date"'),
        ("structured", 'fields = ["intent"]'),
        ("structured", 'mode = "tool_call"\nfields = ["a.b"]'),
        ("exact", 'unit = "usd"'),
        ("free_text", 'required_terms = "a"'),
        ("free_text", 'banned_phrases = [""]'),
    ]:
        with pytest.raises(ConfigError):
            parse(family, bad)


# evaluate() on anything a model can write

PIECES = list('aA1.,:%$"{}[]()- \n\t\\/') + ["đ", "ộ", "\u0301", "\u200b", "\u202e", "\x00", "\x1b", "\ud800", "😀"]
PIECES += ["triệu", "không có", "intent", "9h", "2026", "tháng", "٣", "²", "1e999", "NaN", "null", "true", "9" * 400]
EVERY = [
    (contract("exact", "match"), "a"),
    (contract("exact", "match", unit="vnd", tolerance=1), ["5 triệu", 7]),
    (contract("exact", "match", unit="percent"), "5%"),
    (contract("exact", "match", tolerance=0.5), 1.5),
    (contract("exact", "match", pattern=r"^\s*\"([a-z_]+)\"\s*$"), "a"),
    (contract("structured", "a.b", fields=["a.b"], unordered=True, normalize=["date", "time"]), {"a": {"b": "9h"}}),
    (contract("structured", "slots_f1"), {"slots": {"date": ["mai"]}}),
    (TOOL, TWO),
    (TOOL, []),
    (contract("short_text", "f1"), ["a"]),
    (contract("short_text", "f1"), []),
    (contract("free_text", "ok", language="vi", check_numbers=True, **TERMS.options), "Trời mưa."),
]


def strings():
    rng = random.Random(20261225)
    for _ in range(300):
        text = "".join(rng.choices(PIECES, k=rng.randrange(30)))
        yield text
        yield js({"a": {"b": text}})
        yield f'{{"slots": {{"date": [{text}]}}}}'


def check(c, expected, text):
    # a tool contract reads the calls, every other family reads the output
    if c.options.get("mode") == "tool_call":
        kws = [{}, {"tool_calls": ({"name": "w", "arguments": text},)}, {"tool_calls": calls(text, text)}]
    else:
        kws = [{}]
    for kw in kws:
        start = time.perf_counter()
        s = evaluate(Row("1", text, text, expected, **kw), c)
        assert time.perf_counter() - start < 20, (c.options, text[:80])  # chrf on 1 MB takes about 3 s
        assert all(0 <= v <= 1 for v in s.values.values()), (c.options, text[:80], s)


@pytest.mark.parametrize("c, expected", EVERY)
def test_random_strings_never_raise(c, expected):
    for text in strings():
        check(c, expected, text)


@pytest.mark.parametrize("c, expected", EVERY)
def test_a_megabyte_is_quick(c, expected):
    for unit in ("9", "a ", "đồng ", '"a', "[", " ", "1.", "😀\x00"):
        check(c, expected, unit * (1_000_000 // len(unit)))
    check(c, expected, '"a"' + " " * 1_000_000 + "x")  # the pattern contract
    check(c, expected, '{"a": {"b": "' + "9" * 1_000_000 + '"}}')
