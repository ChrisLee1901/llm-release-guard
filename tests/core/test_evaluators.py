import json

import pytest

from lrg.core.config import ConfigError
from lrg.core.evaluators import evaluate
from lrg.core.text import chrf, normalize, token_f1
from lrg.core.types import Contract, Row

PRIMARY = {"exact": "match", "structured": "valid", "short_text": "f1", "free_text": "ok", "custom": "x"}


def contract(family, primary=None, **options):
    primary = primary or (PRIMARY[family],)
    return Contract("c", family, 0.05, 0.05, 300, primary, (), None, None, options, None)


def row(output, expected=None, input="", **kw):
    return Row("1", input, output, expected, **kw)


def test_text():
    assert normalize("  Ma\u0301 ") == "má"
    assert token_f1("ma", "má") == 0
    assert token_f1("năm 1945", "1945") == pytest.approx(2 / 3)
    assert token_f1("", "") == 1 and token_f1("", "a") == 0
    assert chrf("Hà Nội", "hà nội") == 1 and chrf("", "") == 1 and chrf("", "a") == 0
    assert chrf("abc", "xyz") == 0
    assert 0 < chrf("trời mưa to", "trời mưa nhỏ") < 1


@pytest.mark.parametrize(
    "family, expected",
    [
        ("exact", "a"),
        ("structured", {"intent": "a", "slots": {}}),
        ("short_text", "a"),
        ("free_text", "a"),
        ("custom", None),
    ],
)
def test_error_row_scores_zero(family, expected):
    s = evaluate(row("a", expected, error="timeout"), contract(family, function="x.py:f"))
    assert s.values and set(s.values.values()) == {0.0} and s.hard_fail and s.reasons == ("error",)


@pytest.mark.parametrize(
    "output, expected, options, match",
    [
        ("Alarm_Set ", "alarm_set", {}, 1),
        ("1.234,5", 1234.5, {"number_format": "vi"}, 1),
        ("1.5", 15, {"number_format": "vi"}, 0),
        ("1,234.5", "1234.5", {"number_format": "en"}, 1),
        ("3.14", 3.145, {"tolerance": 0.01}, 1),
        ("3.14", 3.2, {"tolerance": 0.01}, 0),
        ("Đáp án: B", "B", {"pattern": "([A-D])\\b"}, 1),
        ("không biết", "B", {"pattern": "([A-D])\\b"}, 0),
        ("2.0", 2, {}, 1),
        ("2", "02", {}, 0),
        ("3.14", 3.145, {"tolerance": 0.005}, 1),
        ("0", 1e-10, {}, 0),
        ("1_5", 15, {}, 0),
        ("1", True, {}, 0),
        ("12345678901234567", 12345678901234568, {}, 0),
        ("nan", 5, {}, 0),
        ("1e999999999", 5, {"tolerance": 1}, 0),
        ("9" * 5000, 5, {"tolerance": 1}, 0),
    ],
)
def test_exact(output, expected, options, match):
    assert evaluate(row(output, expected), contract("exact", **options)).values == {"match": match}


EXPECTED = {"intent": "alarm_set", "slots": {"date": ["mai"], "time": ["chín giờ"]}}
STRUCTURED = contract("structured", ("intent", "slots_f1"), required=["intent", "slots"])


def answer(slots, intent="alarm_set"):
    return json.dumps({"intent": intent, "slots": slots}, ensure_ascii=False)


@pytest.mark.parametrize(
    "output, reason",
    [
        ("Đây: " + answer({}), "not_json"),
        (answer({}) + " xong", "not_json"),
        ('{"intent": "alarm_set"}', "missing:slots"),
        ('{"intent": "alarm_set", "intent": "x", "slots": {}}', "duplicate_key"),
        ('{"intent": "alarm_set", "slots": {}, "note": "x"}', "extra:note"),
        ('{"intent": 3, "slots": {}}', "type:intent"),
        (answer({"date": "mai"}), "type:slots"),
        ("[1]", "not_object"),
        ('{"intent": "alarm_set", "slots": {}, "a,b": 1}', "extra:a,b"),
        ('{"intent": NaN, "slots": {}}', "not_json"),
        ('{"intent": "alarm_set", "slots": ' + "[" * 900 + "]" * 900 + "}", "not_json"),
    ],
)
def test_structured_invalid_scores_zero(output, reason):
    s = evaluate(row(output, EXPECTED), STRUCTURED)
    assert s.values == {"valid": 0, "intent": 0, "slots_f1": 0} and s.hard_fail and s.reasons == (reason,)


def test_structured():
    s = evaluate(row(answer({"date": [" MAI "]}), EXPECTED), STRUCTURED)
    assert s.values == {"valid": 1, "intent": 1, "slots_f1": pytest.approx(2 / 3)} and not s.hard_fail
    empty = {"intent": "alarm_set", "slots": {}}
    assert evaluate(row(answer({}), empty), STRUCTURED).values["slots_f1"] == 1
    assert evaluate(row(answer({}, "other"), empty), STRUCTURED).values["intent"] == 0
    assert evaluate(row(answer({"date": ["mai"]}), empty), STRUCTURED).values["slots_f1"] == 0


def test_structured_needs_expected():
    with pytest.raises(ValueError, match="expected"):
        evaluate(row("{}"), STRUCTURED)


@pytest.mark.parametrize("depth", [60, 900, 5000, 200_000])
def test_deeply_nested_output_never_crashes(depth):
    deep = "[" * depth + "]" * depth
    s = evaluate(row('{"n": ' + deep + "}", {"n": 1}), contract("structured"))
    assert s.hard_fail and s.reasons == ("not_json",)
    tool = ({"name": "weather", "arguments": '{"city": ' + deep + "}"},)
    assert evaluate(row("", CALL, tool_calls=tool), TOOL).hard_fail


@pytest.mark.parametrize("got, want", [('[["a", 1]]', {"a": [1]}), ("[]", {}), ('[["a", 1]]', {"a": 1})])
def test_a_list_is_not_an_object(got, want):
    s = evaluate(row('{"n": [' + got + "]}", {"n": [want]}), contract("structured", ("n",)))
    assert s.values["n"] == 0


def test_primary_metric_the_evaluator_does_not_give():
    with pytest.raises(ConfigError, match="slot_f1"):
        evaluate(row(answer({}), EXPECTED), contract("structured", ("slot_f1",)))


TOOL = contract("structured", ("call",), mode="tool_call")
CALL = {"name": "weather", "arguments": {"city": ["Hà Nội", "Hanoi"], "days": [3], "unit": ["units", ""]}}


def call(arguments, name="weather", as_string=True):
    arguments = json.dumps(arguments) if as_string else arguments
    return {"type": "function", "function": {"name": name, "arguments": arguments}}


@pytest.mark.parametrize(
    "calls, values",
    [
        ([call({"city": "hà nội", "days": 3})], (1, 1)),
        ([call({"days": 3, "unit": "units", "city": "Hanoi"})], (1, 1)),
        ([call({"city": "Hanoi", "days": 3}, as_string=False)["function"]], (1, 1)),
        ([call({"city": "Huế", "days": 3})], (0, 1)),
        ([call({"city": "Hanoi"})], (0, 1)),
        ([call({"city": "Hanoi", "days": 3, "extra": 1})], (0, 1)),
        ([call({"city": "Hanoi", "days": True})], (0, 1)),
        ([call({"city": "Hanoi", "days": 3}, "news")], (0, 0)),
        ([call({"city": "Hanoi", "days": 3})] * 2, (0, 0)),
    ],
)
def test_tool_call(calls, values):
    s = evaluate(row("", CALL, tool_calls=tuple(calls)), TOOL)
    assert (s.values["call"], s.values["call_name"]) == values and not s.hard_fail


@pytest.mark.parametrize("calls", [(), ({"name": "weather", "arguments": '{"days": 3, "days": 4}'},)])
def test_tool_call_broken(calls):
    s = evaluate(row("", CALL, tool_calls=calls), TOOL)
    assert s.values == {"call": 0, "call_name": 0} and s.hard_fail


def test_short_text_takes_the_best_answer():
    c = contract("short_text")
    assert evaluate(row("năm 1945", ["1954", "1945"]), c).values["f1"] == pytest.approx(2 / 3)
    assert evaluate(row("má", "ma"), c).values["f1"] == 0
    assert evaluate(row("", "%"), c).values["f1"] == 0 and evaluate(row("%", "%"), c).values["f1"] == 1


FREE = contract("free_text", ("ok",), language="vi", check_numbers=True)


@pytest.mark.parametrize(
    "output, kw, reason",
    [
        ("   ", {}, "empty"),
        ("\u200b\ufeff\n", {}, "empty"),
        ("Trời đẹp.", {"finish_reason": "length"}, "truncated"),
        ("rất là rất đẹp " * 5, {}, "repetition"),
        ("This answer is written entirely in the English language.", {}, "wrong_language"),
        ("Có 25 người.", {"input": "Có 24 người."}, "new_number"),
    ],
)
def test_free_text_violations(output, kw, reason):
    s = evaluate(row(output, **kw), FREE)
    assert s.values == {"ok": 0} and s.hard_fail and reason in s.reasons


def test_free_text_ok():
    s = evaluate(row("Doanh thu đạt 1000 tỷ đồng.", input="doanh thu 1.000 tỷ"), FREE)
    assert s.values == {"ok": 1} and not s.hard_fail and s.reasons == ()
    assert evaluate(row("Short English."), FREE).values == {"ok": 1}  # under 40 characters
    assert evaluate(row("Có 25 người."), contract("free_text")).values == {"ok": 1}  # check_numbers off


def test_free_text_refusal_warns_and_chrf():
    s = evaluate(row("Xin lỗi, tôi không thể giúp.", "Trời mưa."), FREE)
    assert s.values["ok"] == 1 and s.reasons == ("warn:refusal",) and 0 <= s.values["chrf"] < 1


def custom(tmp_path, monkeypatch, body):
    (tmp_path / "my.py").write_text(f"def score(row):\n    {body}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return contract("custom", ("len",), function="my.py:score")


def test_custom(tmp_path, monkeypatch):
    c = custom(tmp_path, monkeypatch, 'return {"len": float(row.output == "a")}')
    assert evaluate(row("a"), c).values == {"len": 1}


@pytest.mark.parametrize(
    "body",
    [
        'return {"len": 2}',
        'return {"len": float("nan")}',
        'return {"other": 1}',
        "return 1",
        "return 1 / 0",
        "raise SystemExit(0)",
    ],
)
def test_custom_bad_result(tmp_path, monkeypatch, body):
    with pytest.raises(ConfigError):
        evaluate(row("a"), custom(tmp_path, monkeypatch, body))


@pytest.mark.parametrize("source", ["raise SystemExit(0)", "import no_such_module", "def score(:"])
def test_custom_file_that_does_not_load(tmp_path, monkeypatch, source):
    (tmp_path / "broken.py").write_text(source, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="broken.py"):
        evaluate(row("a"), contract("custom", function="broken.py:score"))


def test_custom_stays_inside_the_working_directory_and_out_of_the_browser(tmp_path, monkeypatch):
    with pytest.raises(ConfigError):
        evaluate(row("a"), contract("custom", function="../x.py:score"))
    c = custom(tmp_path, monkeypatch, 'return {"len": 1}')
    monkeypatch.setattr("sys.platform", "emscripten")
    with pytest.raises(ConfigError, match="trình duyệt"):
        evaluate(row("a"), c)
