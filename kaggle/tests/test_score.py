import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

import score as sc  # noqa: E402

LABELS = {"alarm_set", "play_music"}
GOOD = '{"intent": "alarm_set", "slots": {"time": ["Chín giờ"]}}'
TRUTH = {"intent": "alarm_set", "slots": {"time": ["chín giờ"], "date": ["thứ sáu"]}}


def test_paired_interval_matches_task_2_1():
    for up, down, want in ((0, 0, (0, -0.0055, 0.0055)), (0, 30, (-0.1, None, -0.0715)), (16, 22, (-0.02, -0.0537, 0.0137))):
        got = sc.paired_interval([1] * up + [-1] * down + [0] * (300 - up - down), 0.05)
        assert all(w is None or g == pytest.approx(w, abs=1e-3) for g, w in zip(got, want, strict=True))
    with pytest.raises(ValueError):
        sc.paired_interval([], 0.05)


@pytest.mark.parametrize("text", [
    None, "", "[]", "{", '{"intent": "alarm_set"}', '{"intent": "nope", "slots": {}}', '{"intent": ["a"], "slots": {}}',
    '{"intent": "alarm_set", "slots": {"time": "x"}}', '{"intent": "alarm_set", "slots": {"time": [1]}}',
    '{"intent": "alarm_set", "slots": {}, "x": 1}', "```json\n" + GOOD + "\n```", "[" * 100_000])
def test_bad_output_is_not_valid(text):
    assert sc.parse_output(text, LABELS) is None


def test_score():
    s = sc.score({"output": GOOD, "latency_ms": 5, "completion_tokens": 9}, TRUTH, LABELS)
    assert (s["intent"], s["ok"], s["exact"], s["slots_f1"]) == (1, 1, 0, pytest.approx(2 / 3))
    assert sc.score({"output": '{"intent": "play_music", "slots": {}}'}, {"intent": "play_music", "slots": {}}, LABELS)["exact"] == 1
    for bad in ({"output": "x"}, {"error": "timeout"}, {"failed": "HTTP 400"}, None):
        s = sc.score(bad, {"intent": "play_music", "slots": {}}, LABELS)
        assert (s["intent"], s["slots_f1"], s["ok"], s["exact"]) == (0, 0, 0, 0)


def rows(n=100, wrong=0, latency=100.0, tokens=20):
    return [{"intent": float(i >= wrong), "slots_f1": 1.0, "ok": 1.0, "missing": False, "latency_ms": latency, "tokens": tokens}
            for i in range(n)]


def test_verdict():
    base = rows()
    assert sc.verdict(base, base, ["intent"])["decision"] == "PROMOTE"
    bad = sc.verdict(base, rows(wrong=10), ["intent"])
    assert (bad["decision"], bad["reasons"]) == ("ROLLBACK", ["worse:intent"])
    # 3 losses of 100: high is above 0 at 0.05/2 and below 0 at 0.05
    assert sc.verdict(base, rows(wrong=3), ["intent"], divide=False)["decision"] == "ROLLBACK"
    held = sc.verdict(base, rows(wrong=3), ["intent"])
    assert (held["decision"], held["reasons"]) == ("HOLD", ["inconclusive:intent"])
    assert sc.verdict(base, rows(latency=151), ["intent"])["reasons"] == ["latency_up"]
    assert sc.verdict(base, rows(latency=150), ["intent"])["decision"] == "PROMOTE"
    assert sc.verdict(base, rows(tokens=31), ["intent"])["reasons"] == ["tokens_up"]
    broken = [{**r, "ok": 0.0} for r in base]
    assert sc.verdict(base, broken, ["intent"])["reasons"] == ["errors_up"]
    assert sc.verdict(base, rows(latency=None, tokens=None), ["intent"])["decision"] == "PROMOTE"
    assert sc.verdict(base, [{**r, "missing": i == 0} for i, r in enumerate(broken)], ["intent"])["decision"] == "HOLD"


def test_changed_compares_parsed_outputs():
    a = {"1": {"output": GOOD}, "2": {"output": "x"}, "3": {"output": GOOD}, "4": {"output": "x"}}
    b = {"1": {"output": GOOD.replace(": ", ":")}, "2": {"output": "x"}, "3": {"output": "x"}, "4": {"output": "y"}}
    assert sc.changed(a, b, LABELS) == 0.5
    assert sc.changed({}, {}, LABELS) is None


def cell(size, intent, valid=1.0, p50=100.0):
    return {"size": size, "intent": intent, "json": valid, "p50": p50}


def test_select():
    small, big = cell(1, 0.66), cell(2, 0.9)
    assert sc.select([cell(1, 0.65), small, big]) == (small, "GO")
    assert sc.select([cell(1, 0.5), big]) == (big, "GO")
    assert sc.select([cell(1, 0.5), cell(2, 0.6), cell(2, 0.9, p50=3001)])[0]["intent"] == 0.6
    assert sc.select([cell(1, 0.9, valid=0.9)])[1] == "ADJUST"
    assert sc.select([cell(1, 0.44), cell(1, 0.9, p50=None)]) == (None, "NO-GO")


def test_grade_edges():
    assert [sc.grade(v, 0.65, 0.45) for v in (0.65, 0.649, 0.45, 0.449, None)] == ["GO", "ADJUST", "ADJUST", "NO-GO", "NO-GO"]
    assert [sc.grade(v, 1500, 3000, low=True) for v in (1500, 1501, 3000, 3001)] == ["GO", "ADJUST", "ADJUST", "NO-GO"]
