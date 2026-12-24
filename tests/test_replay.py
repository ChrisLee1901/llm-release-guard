"""The eight replay records of the web demo. Reads only committed files, so it runs without runs/."""

import json
import re
from pathlib import Path

import export_replay as replay

from lrg.core.types import Contract, Row

DATA = Path(__file__).parents[1] / "web" / "public" / "data"
FIELDS = {"schema", "id", "title", "contract", "change", "recorded_at", "hardware", "verdict", "failures"}
VERDICT = {"decision", "reasons", "metrics", "slices", "n", "contract", "stable_id", "candidate_id"}
METRIC = {"name", "n", "stable", "candidate", "delta", "low", "high"}


def read(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def records():
    return [read(entry["id"]) for entry in read("index")["records"]]


def test_record_from_rows():
    contract = Contract("c", "exact", 0.05, 0.05, 1, ("match",), (), None, None, {}, None)
    stable = [Row(str(i), f"q{i}", "a", "a") for i in range(30)]
    bad = [Row(str(i), f"q{i}", "b", "a") for i in range(30)]
    verdict, failures = replay.judge(contract, list(zip(stable, bad, strict=True)), "s", "c")
    assert verdict["decision"] == "ROLLBACK" and len(failures) == 20
    assert failures[0] == {"input": "q0", "expected": "a", "stable": "a", "candidate": "b"}


def test_index_matches_the_files():
    index = read("index")
    ids = [entry["id"] for entry in index["records"]]
    assert index["schema"] == 1 and len(set(ids)) == 8
    assert {p.stem for p in DATA.glob("*.json")} == {*ids, "index"}
    for entry, record in zip(index["records"], records(), strict=True):
        assert entry == {
            "id": record["id"],
            "title": record["title"],
            "contract": record["contract"],
            "decision": record["verdict"]["decision"],
        }


def test_schema():
    for r in records():
        assert set(r) == FIELDS and r["schema"] == 1
        for text in (r["title"], r["change"]):
            assert set(text) == {"vi", "en"} and all(text.values())
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", r["recorded_at"]) and "T4" in r["hardware"]
        v = r["verdict"]
        assert set(v) == VERDICT and v["contract"] == r["contract"]
        assert v["decision"] in ("PROMOTE", "HOLD", "ROLLBACK", "PAUSE") and v["reasons"] and v["n"] >= 100
        assert v["metrics"] and all(set(m) == METRIC for m in v["metrics"] + v["slices"])
        assert len(r["failures"]) <= 20
        for f in r["failures"]:
            assert set(f) == {"input", "expected", "stable", "candidate"}
            assert all(isinstance(f[k], str) for k in ("input", "stable", "candidate"))


def test_covers_every_family_and_decision():
    assert {r["contract"] for r in records()} == {
        "massive-json",
        "massive-intent",
        "qa-short",
        "summary-free",
        "tool-call",
    }
    assert {r["verdict"]["decision"] for r in records()} == {"PROMOTE", "HOLD", "ROLLBACK"}


def test_no_summary_text():
    # WikiLingua is CC BY-NC-SA: numbers only, no input, answer or output (ADR 0003)
    assert [r["failures"] for r in records() if r["contract"] == "summary-free"] == [[]]


def test_small_and_free_of_machine_paths():
    files = list(DATA.glob("*.json"))
    assert sum(p.stat().st_size for p in files) < 2_000_000
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"[A-Za-z]:\\\\|\\\\Users|/Users/|/home/|/kaggle/|\bADMIN\b", text), path.name
