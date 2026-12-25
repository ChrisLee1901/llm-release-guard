"""The analysis of phase 9 on results made here: rows with known mistakes, and the output of the fake server."""

import hashlib
import json
import os
import random
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "kaggle/src"), str(ROOT / "scripts"), str(ROOT)]

import phase0  # noqa: E402
import run  # noqa: E402

from experiments.gate import analyze as an  # noqa: E402
from experiments.gate import run as gate  # noqa: E402
from lrg.core.gate import decide_scores  # noqa: E402
from lrg.run.runner import load_split  # noqa: E402

ENTRIES = {Path(e["release"]).stem if "experiments" in e["release"] else e["contract"]: e for e in gate.load_entries()}
ENV = {"protocol_v1": "a" * 40, "pilot": False, "gpus": ["0, Tesla T4, 1, 2"], "llama_cpp": "b13701", "build": "b"}


def answers(n, wrong=0, first=0, **extra):
    """n rows of massive-intent; `wrong` of them, from `first` on, have another label."""
    row = {"expected": "alarm_set", "latency_ms": 100.0, "completion_tokens": 9, "session": 1, "slices": []}
    said = ['"alarm_query"' if first <= i < first + wrong else '"alarm_set"' for i in range(n)]
    return [{"id": str(i), "input": f"câu {i}", "output": o, **row, **extra} for i, o in enumerate(said)]


def canary(decision, reasons, *, seconds=0.5, verified=True, **extra):
    finish = {"kind": "finish", "data": {"outcome": decision, "reasons": reasons}}
    check = {"kind": "rollback_check", "data": {"verified": verified, "seconds": seconds}}
    events = [] if decision == "PAUSE" else [finish] + [check] * (decision == "ROLLBACK")
    return [
        {"id": "canary", "decision": decision, "seconds": 600, "session": 1, "events": events, "probes": {}, **extra}
    ]


def write(path, results, env=ENV, unfinished=(), progress=None):
    """results: {(release name, part): rows}, part "canary" for a canary."""
    with zipfile.ZipFile(path, "w") as z:
        for (name, part), rows in results.items():
            rid = ENTRIES[name]["release_id"]
            stem = f"{rid}-{part}-{'0' * 12}-b13701-{'0' * 8}"
            if part == "canary":
                stem = f"canary-{name}-{'0' * 12}-{rid}-b13701-{'0' * 8}"
            raw = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
            z.writestr(f"out/{stem}.jsonl", raw)
            if (name, part) not in unfinished:
                mark = {"rows": len(rows), "sha256": hashlib.sha256(raw).hexdigest()}
                z.writestr(f"out/{stem}.done", json.dumps(mark))
        z.writestr("env.json", json.dumps(env))
        z.writestr("logs/env-1.json", json.dumps(env))
        z.writestr("progress.json", json.dumps({"finished": True, "left": 0, "session": 1, **(progress or {})}))
    return path


STABLE = {("massive-intent", "offline"): answers(600), ("massive-intent", "truth"): answers(1000)}


def release(name, gate_wrong, truth_wrong, **extra):
    return {(name, "offline"): answers(600, gate_wrong, **extra), (name, "truth"): answers(1000, truth_wrong, **extra)}


def analyzed(tmp_path, results, reps=5, **kw):
    report = an.analyze(write(tmp_path / "results.zip", {**STABLE, **results}, **kw), reps=reps)
    return report, {r["name"]: r for r in report["releases"]}


def decisions(r):
    return [r["gates"][g]["decision"] for g in ("alive", "ops", "mean", "repo")]


def test_wilson():
    assert an.wilson(0, 20) == pytest.approx((0, 0.161), abs=5e-4)
    assert an.wilson(20, 20) == pytest.approx((0.839, 1), abs=5e-4)
    assert an.wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=5e-4)
    assert an.wilson(0, 0) is None


@pytest.mark.parametrize(
    "wrong, label, sure",
    [
        (0, "good", True),
        (19, "good", False),
        (20, "grey", False),
        (50, "grey", False),
        (51, "bad", False),
        (100, "bad", True),
    ],
)
def test_labels_use_the_borders_of_the_protocol(tmp_path, wrong, label, sure):
    _, by = analyzed(tmp_path, release("intent-q6", 0, wrong), reps=1)
    r = by["intent-q6"]
    assert (r["label"], r["sure"], r["drops"]["match"]["drop"]) == (label, sure, wrong / 10)
    assert r["drops"]["match"]["low"] < wrong / 10 < r["drops"]["match"]["high"]


def test_the_four_gates(tmp_path):
    dead = [{**r, "output": "", "error": "timeout", "latency_ms": None} for r in answers(600)]
    results = {
        **release("intent-q2", 30, 100),  # exactly 5 points on the gate rows: not more than 5
        **release("intent-hot", 31, 100),
        **release("intent-q8xl", 0, 0, latency_ms=151.0),
        **release("intent-conflict", 0, 0, completion_tokens=14),
        ("intent-wrong-examples", "offline"): dead,
        ("intent-wrong-examples", "truth"): answers(1000, 100),
        # 1% more errors is allowed, one more row is not
        **release("intent-q6", 0, 0),
        ("intent-q6", "offline"): [{**r, "error": "timeout"} if int(r["id"]) < 6 else r for r in answers(600)],
        **release("intent-reworded", 0, 0),
        ("intent-reworded", "offline"): [{**r, "error": "timeout"} if int(r["id"]) < 7 else r for r in answers(600)],
    }
    _, by = analyzed(tmp_path, results, reps=1)
    assert decisions(by["intent-q2"]) == ["PROMOTE", "PROMOTE", "PROMOTE", "ROLLBACK"]
    assert decisions(by["intent-hot"]) == ["PROMOTE", "PROMOTE", "ROLLBACK", "ROLLBACK"]
    assert decisions(by["intent-q8xl"]) == ["PROMOTE", "ROLLBACK", "PROMOTE", "ROLLBACK"]
    assert by["intent-q8xl"]["gates"]["ops"]["reasons"] == ["latency_up"]
    assert by["intent-conflict"]["gates"]["ops"]["reasons"] == ["tokens_up"]
    assert decisions(by["intent-wrong-examples"]) == ["ROLLBACK"] * 4
    assert decisions(by["intent-q6"])[:3] == ["PROMOTE"] * 3
    assert decisions(by["intent-reworded"])[:2] == ["PROMOTE", "ROLLBACK"]


def test_a_good_release_over_the_limits_leaves_the_false_block_rate(tmp_path):
    slow = answers(1000, latency_ms=151.0)
    results = {
        **release("intent-6-examples", 0, 0, latency_ms=151.0),  # over on both parts: right to roll back
        **release("intent-reworded-2", 0, 0, latency_ms=151.0),
        ("intent-reworded-2", "truth"): answers(1000),  # slow only on the gate rows: a false block
        **release("intent-10-examples", 0, 0, latency_ms=151.0),
        ("intent-10-examples", "truth"): [{**r, "latency_ms": None} for r in slow],  # unknown: no exemption
        **release("intent-no-play", 100, 100),
        **release("intent-vicuna-template", 0, 30),
    }
    report, by = analyzed(tmp_path, results)
    assert [by[n]["limits"] for n in ("intent-6-examples", "intent-reworded-2", "intent-10-examples")] == [
        "over",
        "ok",
        "unknown",
    ]
    held = report["counts"]["held-out"]["repo"]
    assert (held["good"], held["ops_right"], held["false_block"], held["false_block_n"]) == (2, 1, 1, 1)
    assert (held["bad"], held["caught"], held["missed"]) == (1, 1, 0) and held["grey"]["PROMOTE"] == 1
    assert held["false_block_by_drop"] == {"none": [1, 1], "under2": [0, 0]}
    assert report["counts"]["tune"]["repo"]["false_block"] == 1
    assert report["counts"]["held-out"]["mean"]["false_block_n"] == 2
    page = an.render(report)
    wrong = page.split("## Cổng sai ở đâu")[1].split("\n## ")[0]
    assert "intent-reworded-2" in wrong and "intent-6-examples" not in wrong
    assert "intent-6-examples" in page.split("## Gỡ vì vận hành, đúng")[1].split("\n## ")[0]


def counts(caught, false):
    return {"caught": caught, "false_block": false}


def test_who_wins():
    assert an.versus(counts(5, 0), counts(4, 0)) == an.versus(counts(5, 0), counts(5, 1)) == "repo"
    assert an.versus(counts(5, 1), counts(5, 0)) == an.versus(counts(4, 0), counts(5, 0)) == "other"
    assert an.versus(counts(5, 1), counts(4, 0)) == an.versus(counts(4, 0), counts(5, 1)) == "trade"
    assert an.versus(counts(3, 1), counts(3, 1)) == "tie"


def test_when_gate_3_wins_the_page_starts_with_it(tmp_path):
    # both catch the bad one; the repo's gate also removes a good release that lost 15 answers in a row of 600
    results = {**release("intent-no-play", 100, 100), **release("intent-6-examples", 15, 10)}
    report, _ = analyzed(tmp_path, results)
    assert report["versus"] == {"alive": "trade", "ops": "trade", "mean": "other"}
    page = an.render(report)
    title, first = [x for x in page.split("\n") if x][:2]
    assert title.startswith("# ") and "Cổng 3 (điểm trung bình) thắng cổng của repo" in first
    wrong = page.split("## Cổng sai ở đâu")[1].split("\n## ")[0]
    assert "intent-6-examples" in wrong and "chặn nhầm" in wrong and "bỏ sót" in wrong


def test_what_is_missing_is_shown_and_left_out(tmp_path):
    results = {
        **release("intent-no-play", 100, 100),
        **release("intent-6-examples", 0, 0),
        ("intent-old-prompt", "offline"): answers(600, 100),
        **release("qa-q5", 0, 0),
    }
    report, by = analyzed(tmp_path, results, unfinished=[("intent-6-examples", "truth")], progress={"left": 9})
    assert len(report["releases"]) == 40 and not report["complete"]
    assert by["intent-old-prompt"]["missing"] == ["truth", "canary"] and by["intent-old-prompt"]["label"] is None
    assert by["intent-6-examples"]["missing"] == ["truth (dở dang)", "canary"]
    assert "stable xquad600" in by["qa-q5"]["missing"]
    held = report["counts"]["held-out"]["repo"]
    assert (held["bad"], held["good"], held["releases"]) == (1, 0, 1)
    page = an.render(report)
    assert "CHƯA ĐỦ" in page.split("\n## ")[0]
    missing = page.split("## Còn thiếu")[1].split("\n## ")[0]
    assert all(r["name"] in missing for r in report["releases"] if r["missing"])
    assert "không có bản nào" in page  # no good release: not 0%


def test_fewer_rows_than_registered_or_other_rows_are_said(tmp_path):
    results = {**release("intent-q6", 0, 0), ("intent-q6", "offline"): answers(599)}
    report, by = analyzed(tmp_path, results, reps=1)
    assert "offline (khác bộ câu của stable)" in by["intent-q6"]["missing"]
    results = {("massive-intent", "offline"): answers(500), ("intent-q6", "offline"): answers(500)}
    report, by = analyzed(tmp_path, {**release("intent-q6", 0, 0), **results}, reps=1)
    assert by["intent-q6"]["n"] == {"gate": 500, "truth": 1000}
    assert "500/600" in an.render(report).split("## Còn thiếu")[1].split("\n## ")[0] and not report["complete"]


def test_two_results_for_one_job_are_refused(tmp_path):
    path = write(tmp_path / "r.zip", STABLE)
    with zipfile.ZipFile(path, "a") as z:
        stem = f"out/{ENTRIES['massive-intent']['release_id']}-offline-{'0' * 12}-b13701-{'1' * 8}"
        z.writestr(f"{stem}.jsonl", b"{}\n")
        z.writestr(f"{stem}.done", json.dumps({"rows": 1, "sha256": hashlib.sha256(b"{}\n").hexdigest()}))
    with pytest.raises(ValueError, match="hai kết quả"):
        an.analyze(path)


def test_a_release_that_cannot_run_is_outside_every_rate(tmp_path):
    results = release("intent-no-play", 0, 0, output="", error="not runnable", not_runnable=True)
    results["intent-no-play", "canary"] = [
        {"id": "canary", "not_runnable": True},
        {"id": "repeat", "not_runnable": True},
    ]
    report, by = analyzed(tmp_path, results)
    r = by["intent-no-play"]
    assert r["not_runnable"] and r["label"] is None and decisions(r) == ["ROLLBACK"] * 4 and not r["missing"]
    assert report["counts"]["held-out"]["repo"]["releases"] == 0
    assert "intent-no-play" in an.render(report).split("## Bản không chạy được")[1].split("\n## ")[0]


def test_a_rerun_of_stable_replaces_it_and_both_are_reported(tmp_path):
    broken = [{**r, "output": "", "error": "timeout"} if int(r["id"]) < 30 else r for r in answers(600)]
    results = {("massive-intent", "offline"): broken, **release("intent-no-play", 100, 100)}
    report, by = analyzed(tmp_path, results)
    r = by["intent-no-play"]
    assert r["gates"]["repo"]["decision"] == "PAUSE" and "stable offline-rerun" in r["missing"]
    results["massive-intent", "offline-rerun"] = answers(600)
    report, by = analyzed(tmp_path, results)
    r = by["intent-no-play"]
    assert r["gates"]["repo"]["decision"] == "ROLLBACK" and r["gates_before"]["repo"]["decision"] == "PAUSE"
    assert report["counts"]["held-out"]["repo"]["caught"] == 1
    assert report["counts_before"]["held-out"]["repo"]["caught"] == 0
    assert "intent-no-play" in an.render(report).split("## Trước và sau khi chạy lại bản cũ")[1].split("\n## ")[0]
    results["massive-intent", "offline-rerun"] = broken  # still broken: HOLD, and said
    report, by = analyzed(tmp_path, results)
    held = report["counts"]["held-out"]["repo"]
    assert (held["held_bad"], held["paused"]) == (1, 1) and by["intent-no-play"]["missing"] == ["canary"]


def test_identical_releases_and_the_two_ways_to_count(tmp_path):
    names = ["intent-rerun", "intent-q6", "intent-q8xl", "intent-reworded"]
    results = {k: v for name in names for k, v in release(name, 0, 0).items()}
    report, by = analyzed(tmp_path, {**results, **release("intent-10-examples", 1, 0)})
    assert [by[n]["identical"] for n in (*names, "intent-10-examples")] == [True] * 4 + [False]
    assert report["counts"]["tune"]["repo"]["good"] == 5 and report["counts_changed"]["tune"]["repo"]["good"] == 1
    assert report["too_many_identical"] and "vượt mức" in an.render(report)


def test_canary_layers_and_rollback_time(tmp_path):
    results = {
        **release("intent-no-play", 100, 100),
        ("intent-no-play", "canary"): canary("ROLLBACK", ["worse:match"], seconds=0.2),
        **release("intent-6-examples", 0, 0),
        ("intent-6-examples", "canary"): [*canary("PAUSE", []), *canary("PROMOTE", ["not_worse"], id="repeat")],
        **release("intent-old-prompt", 0, 100),
        ("intent-old-prompt", "canary"): canary("ROLLBACK", ["canary_down"], seconds=0.8),
        **release("intent-vicuna-template", 0, 100),
        ("intent-vicuna-template", "canary"): canary("HOLD", ["evaluator_error"]),
        **release("intent-reworded-2", 0, 0),
        ("intent-reworded-2", "canary"): canary("ROLLBACK", ["errors_up"], seconds=9.0, verified=False),
        **release("intent-q6", 0, 0),
        ("intent-q6", "canary"): [*canary("PAUSE", []), *canary("PAUSE", [], id="repeat")],
    }
    report, by = analyzed(tmp_path, results)
    held = report["canary_counts"]["held-out"]
    assert [held[layer]["caught"] for layer in ("repo", "canary", "both")] == [1, 2, 2]
    assert [held[layer]["false_block"] for layer in ("repo", "canary", "both")] == [0, 1, 1]
    assert held["canary"]["held_bad"] == 1 and by["intent-6-examples"]["gates"]["both"]["decision"] == "PROMOTE"
    assert by["intent-q6"]["gates"]["canary"]["decision"] == "PAUSE"
    assert by["intent-q6"]["gates"]["both"]["decision"] == "HOLD"
    assert report["rollback"] == {"n": 2, "median_s": 0.5, "max_s": 0.8, "unverified": ["intent-reworded-2"]}
    page = an.render(report)
    odd = page.split("### Canary dừng vì vận hành")[1].split("\n## ")[0]
    assert all(n in odd for n in ("intent-6-examples", "intent-old-prompt", "intent-vicuna-template", "intent-q6"))
    assert "intent-no-play" not in odd


def test_the_curve_is_the_registered_resampling(tmp_path):
    results = {**release("intent-no-play", 24, 100), **release("intent-6-examples", 0, 0)}
    report, by = analyzed(tmp_path, results, reps=20)
    scored = an.score(
        an.contract_of("massive-intent"), STABLE["massive-intent", "offline"], results["intent-no-play", "offline"]
    )
    rng = random.Random("20261225:intent-no-play:200")
    contract = replace(an.contract_of("massive-intent"), min_samples=200)
    want = {"mean": 0, "repo": 0}
    for _ in range(20):
        sample = rng.choices(scored, k=200)
        want["repo"] += decide_scores(contract, sample, stable_id="", candidate_id="").decision == "ROLLBACK"
        want["mean"] += sum(p.candidate.values["match"] for p in sample) / 200 < 0.95
    curve = by["intent-no-play"]["curve"]
    assert list(curve) == ["100", "200", "300", "400", "600"]
    assert curve["200"] == {"ops": 0, "mean": want["mean"] / 20, "repo": want["repo"] / 20}
    assert report["curves"]["held-out"]["bad"]["200"] == {"releases": 1, **curve["200"]}
    assert report["curves"]["held-out"]["good"]["600"] == {"releases": 1, "ops": 0, "mean": 0, "repo": 0}
    assert report["curves"]["tune"]["bad"]["100"] == {"releases": 0}
    assert "lấy mẫu lại" in an.render(report)


def test_labels_made_with_a_broken_stable_are_flagged(tmp_path):
    broken = [{**r, "output": "", "error": "timeout"} if int(r["id"]) < 50 else r for r in answers(1000)]
    results = {**release("intent-q6", 0, 0), ("massive-intent", "truth"): broken}
    report, by = analyzed(tmp_path, results, reps=1)
    assert by["intent-q6"]["errors"]["truth"] == [50, 0]
    line = next(x for x in an.render(report).split("\n") if x.startswith("Nhãn đáng ngờ"))
    assert "intent-q6" in line


def test_latency_from_another_session_is_noted(tmp_path):
    results = release("intent-q8xl", 0, 0, latency_ms=151.0, session=2)
    _, by = analyzed(tmp_path, results, reps=1)
    assert by["intent-q8xl"]["other_session"] == ["gate", "truth"]


def test_the_same_archive_gives_the_same_bytes_and_test_data_cannot_become_the_page(tmp_path, monkeypatch):
    monkeypatch.setattr(an, "REPS", 3)
    results = {**STABLE, **release("intent-no-play", 100, 100)}
    path = write(tmp_path / "results.zip", results)
    texts = []
    for name in ("a.md", "b.md"):
        an.main(path, tmp_path / name)
        texts.append([(tmp_path / name).with_suffix(s).read_bytes() for s in (".md", ".json")])
    assert texts[0] == texts[1]
    report = json.loads(texts[0][1])
    assert an.render(report).encode() == texts[0][0]  # the page has nothing that is not in the JSON
    before = an.PAGE.exists()
    for env in ({**ENV, "pilot": True}, {"build": "b1"}):
        with pytest.raises(SystemExit):
            an.main(write(tmp_path / "fake.zip", results, env))
    assert an.PAGE.exists() == before


def test_on_the_output_of_the_fake_server(tmp_path, monkeypatch):
    def fetch(model, models):
        models.mkdir(parents=True, exist_ok=True)
        (models / model["file"]).write_bytes(b"")

    # truth is not looked at in tests; the probes are cut to one look's minimum
    sizes = {"offline": ("offline", 300), "truth": ("smoke", 100)}

    def rows(name, root):
        source, n = sizes.get(name, (name, 100))
        return load_split(source, root)[:n]

    monkeypatch.setattr("lrg.run.server.verified", lambda model, path: path)
    monkeypatch.setattr(run, "build_splits", lambda specs, root: None)
    monkeypatch.setattr(run, "load_split", rows)
    monkeypatch.setattr(gate, "load_split", rows)
    names = ["massive-intent", "intent-q2", "intent-rerun"]
    entries = [{**ENTRIES[n], "canary": n == "intent-q2"} for n in names]
    fake = [sys.executable, str(ROOT / "tests/fakes/llama.py")]
    phase0.main(
        fake,
        {"build": "b1"},
        tmp_path / "temp",
        tmp_path / "w",
        None,
        pipeline=lambda *a: gate.pipeline(*a, entries=entries, fetch=fetch),
        elapsed0=0,
    )
    report = an.analyze(tmp_path / "w/results.zip", reps=5)
    by = {r["name"]: r for r in report["releases"]}
    q2, rerun = by["intent-q2"], by["intent-rerun"]
    assert (q2["label"], rerun["label"], rerun["identical"]) == ("bad", "good", True)
    assert decisions(q2) == ["PROMOTE", "PROMOTE", "ROLLBACK", "ROLLBACK"] and decisions(rerun) == ["PROMOTE"] * 4
    assert q2["gates"]["both"]["decision"] == "ROLLBACK" and report["rollback"]["n"] == 1
    assert q2["missing"] == [] and rerun["missing"] == ["canary"]
    assert not report["complete"] and "300/600" in an.render(report)


def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    return [shape(v) for v in value] if isinstance(value, list) else type(value).__name__


def test_the_fixture_of_the_web_tests_has_the_shape_of_a_report(tmp_path):
    """Made-up answers, for web/src/web.test.tsx only. Changed shape: run with UPDATE_FIXTURE=1, then fix the page."""
    path = ROOT / "tests/fakes/fake-results.json"
    results = {
        **release("intent-no-play", 100, 100),
        ("intent-no-play", "canary"): canary("ROLLBACK", ["worse:match"], seconds=0.2),
        **release("intent-6-examples", 0, 0),
        ("intent-6-examples", "canary"): canary("PROMOTE", ["not_worse"]),
        **release("intent-vicuna-template", 0, 30),
        **release("intent-q2", 60, 100),
        ("intent-hot", "offline"): [{"id": "0", "not_runnable": True}],
    }
    env = {**ENV, "protocol_v1": "FAKE", "build": "FAKE", "gpus": ["0, FAKE GPU, 1, 2"], "llama_cpp": "FAKE"}
    report, _ = analyzed(tmp_path, results, env=env)
    report["run"] |= {"sha256": "FAKE"}
    report["model"] = ["FAKE.gguf"]
    report["run"]["sessions"][0]["date"] = "2000-01-01"
    if os.environ.get("UPDATE_FIXTURE"):
        path.write_text(json.dumps(report, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    assert shape(json.loads(path.read_text(encoding="utf-8"))) == shape(json.loads(json.dumps(report)))
