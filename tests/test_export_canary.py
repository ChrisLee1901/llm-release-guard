"""The canary timeline of the web demo: how it is derived, and the committed file. Runs without runs/."""

import json
from pathlib import Path

import export_canary
import pytest

from lrg.run.runner import load_split

DATA = Path(__file__).parents[1] / "web" / "public" / "data" / "canary.json"
AT = "2026-01-01T00:00:{:06.3f}Z"
PROBES = [[f"{look}{i}" for i in range(2)] for look in (1, 2, 3)]


def answer(i, intent):
    out = json.dumps({"intent": intent, "slots": {}})
    return {"id": i, "input": "q", "output": out, "expected": {"intent": "a", "slots": {}}}


def recorded(*events):
    kinds = [{"at": AT.format(at), "kind": kind, "data": data} for at, kind, data in events]
    wrong = {"10", "20", "21"}
    ids = [i for look in PROBES for i in look]
    probes = {"stable": [answer(i, "a") for i in ids], "canary": [answer(i, "b" if i in wrong else "a") for i in ids]}
    return kinds, probes


METRICS = [
    {"name": "intent", "n": 4, "stable": 1.0, "candidate": 0.25, "delta": -0.75, "low": -1.0, "high": 0.0},
    {"name": "no_error", "n": 4, "stable": 1.0, "candidate": 1.0, "delta": 0.0, "low": 0.0, "high": 0.0},
]
LOOK = {"decision": None, "reasons": [], "metrics": []}
END = {"decision": "ROLLBACK", "reasons": ["worse:intent"]}


def test_steps_and_scores():
    events, probes = recorded(
        (1, "start", {}),
        (1.5, "advance", {"weight": 10, "look": 1}),
        (5, "look", {"look": 1, "n": 2, **LOOK}),
        (5.1, "live_check", {"look": 1}),
        (5.2, "advance", {"weight": 50, "look": 2}),
        (9, "look", {"look": 2, "n": 4, **END, "metrics": METRICS}),
        (9.1, "finish", {"outcome": "ROLLBACK", "reasons": ["worse:intent"]}),
        (10, "rollback_check", {"verified": True, "releases": ["s"] * 5, "seconds": 0.9}),
    )
    steps, metrics = export_canary.timeline(events, probes, PROBES)
    assert [(s["at_s"], s["kind"]) for s in steps] == [
        (0.5, "weight"), (4, "look"), (4.2, "weight"), (8, "look"), (8.1, "finish"), (9, "rollback_check"),
    ]  # fmt: skip
    first, last = (s for s in steps if s["kind"] == "look")
    # look 1 has no scores in the record, so they come from its probe rows only
    assert first["scores"][0] == {"name": "intent", "stable": 1.0, "candidate": 0.5} and first["decision"] is None
    assert last["scores"][0] == {"name": "intent", "stable": 1.0, "candidate": 0.25}
    assert steps[-1] == {"at_s": 9, "kind": "rollback_check", "verified": True, "answers": 5, "seconds": 0.9}
    assert metrics == METRICS


def test_scores_that_do_not_match_the_record_are_refused():
    wrong = [{**METRICS[0], "candidate": 0.5}]
    events, probes = recorded((1, "start", {}), (9, "look", {"look": 2, "n": 4, **END, "metrics": wrong}))
    with pytest.raises(ValueError, match="intent"):
        export_canary.timeline(events, probes, PROBES)


def test_an_event_the_page_cannot_show_is_refused():
    events, probes = recorded((1, "start", {}), (2, "pause", {}))
    with pytest.raises(ValueError, match="pause"):
        export_canary.timeline(events, probes, PROBES)


def test_committed_file_says_what_adr_0004_says():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    assert data["recorded_at"] == "2026-12-25" and "2x Tesla T4" in data["hardware"]
    assert data["traffic"] == "simulated"
    good, bad = data["rollouts"]
    assert (good["decision"], bad["decision"]) == ("PROMOTE", "ROLLBACK")
    assert [s["weight"] for s in good["steps"] if s["kind"] == "weight"] == [10, 50, 100]
    assert [s["weight"] for s in bad["steps"] if s["kind"] == "weight"] == [10]
    assert [s["n"] for s in good["steps"] if s["kind"] == "look"] == [300, 600, 900]
    assert (good["requests"]["sent"], bad["requests"]["sent"]) == (1515, 484)
    assert bad["steps"][-1]["seconds"] == 1.74 and bad["steps"][-1]["verified"]
    scores = {m["name"]: (round(m["stable"], 3), round(m["candidate"], 3)) for m in bad["metrics"]}
    assert scores == {"intent": (0.777, 0.133), "slots_f1": (0.586, 0.177), "no_error": (1.0, 0.997)}
    assert {m["name"]: m["n"] for m in good["metrics"]}["intent"] == 900
    assert all(r["model"] == dict.fromkeys(("stable", "candidate"), "Qwen3.5-0.8B-Q8_0.gguf") for r in (good, bad))


def test_no_question_or_answer_text_is_in_the_file():
    text = DATA.read_text(encoding="utf-8")
    assert not any(row["input"] in text for row in load_split("probe1", export_canary.ROOT) if len(row["input"]) > 12)
