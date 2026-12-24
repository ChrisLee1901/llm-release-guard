import json
import sys
from pathlib import Path

import pytest

KAGGLE = Path(__file__).parents[1]
sys.path[:0] = [str(KAGGLE / "src"), str(KAGGLE.parent / "scripts")]

import analyze_phase0  # noqa: E402
import experiment as ex  # noqa: E402
import phase0  # noqa: E402
import session  # noqa: E402

FAKE = [sys.executable, str(Path(__file__).with_name("fake_server.py"))]
SMOKE = phase0.load("smoke")
Q8 = "Qwen3.5-0.8B-Q8_0.gguf"


def content(prompt):
    return prompt if isinstance(prompt, str) else "\n".join(m["content"] for m in prompt)


def test_prompts():
    p1, p2, p3 = (ex.messages(SMOKE[0], s) for s in ex.PROMPTS)
    assert p1[0] == p2[0] == p3[0] and all(i in p1[0]["content"] for i in [*ex.intents(), *ex.slot_names()])
    assert [m[1]["content"].count("Request: ") for m in (p1, p2, p3)] == [1, 9, 9]
    assert p3[1]["content"].endswith(f"Request: {SMOKE[0]['input']}\nJSON:")
    assert ex.nearest("tăng âm lượng")[-1]["expected"]["intent"] == "audio_volume_up"
    assert len(ex.intents()) == 60 and len(ex.slot_names()) == 55


@pytest.mark.parametrize("path", ex.PATHS)
def test_variants_differ_only_where_they_should(path):
    jobs = ex.variant_jobs({"model": Q8, "path": path, "prompt": "P3"}, SMOKE, "smoke")
    assert list(jobs) == ["stable", *ex.GOOD, *ex.BAD] and len({j["id"] for j in jobs.values()}) == 10
    stable = jobs["stable"]
    differs = {n: {i for i in stable["prompts"] if j["prompts"][i] != stable["prompts"][i]} for n, j in jobs.items()}
    everything = {r["id"] for r in SMOKE}
    assert differs["broken-calendar"] == {r["id"] for r in SMOKE if r["slices"] == ["calendar"]}
    assert not any("calendar_" in content(jobs["broken-calendar"]["prompts"][i]) for i in differs["broken-calendar"])
    assert jobs["broken-calendar"]["config"] == stable["config"] == jobs["rerun"]["config"]
    assert differs["reworded"] == differs["half-labels"] == everything
    assert not differs["rerun"] and not differs["q2"] and not differs["max-16-tokens"] and not differs["card-params"]

    order = [r["id"] in differs["broken-calendar"] for r in jobs["broken-calendar"]["rows"]]
    assert order == sorted(order)  # one switch of system prompt, so cache misses cannot look like a slower variant
    assert all(j["rows"] == SMOKE for n, j in jobs.items() if n != "broken-calendar")

    half = jobs["half-labels"]
    kept = set(ex.half_labels())
    for prompt in half["prompts"].values():
        assert content(prompt).count("Request: ") == 1
        listed = content(prompt).split("exactly one of: ")[1].split(".\n")[0].split(", ")
        assert set(listed) == kept and len(listed) == 30
    request = half["config"]["request"]
    sent = {"chat-schema": lambda: request["response_format"]["json_schema"]["schema"],
            "completion-schema": lambda: request["json_schema"], "chat-free": lambda: None}[path]()
    assert sent is None or set(sent["properties"]["intent"]["enum"]) == kept

    wrong = jobs["wrong-template"]
    if path == "completion-schema":
        assert all("<|im_start|>" in p for p in stable["prompts"].values())
        assert all("<|im_start|>" not in p and "[INST]" in p for p in wrong["prompts"].values())
    else:
        assert wrong["prompts"] == stable["prompts"] and "--chat-template" in wrong["config"]["server"]
    assert jobs["max-16-tokens"]["config"]["request"]["max_tokens"] == 16
    assert jobs["card-params"]["config"]["request"]["presence_penalty"] == 2.0
    assert "UD-Q2" in jobs["q2"]["model"] and "UD-Q8" in jobs["better-quant"]["model"]


def fake_run(damage, seen=None):
    """run() without servers: right answers, except where damage(job, row) returns another row."""
    def run(jobs, together=False):
        if seen is not None:
            seen.extend(jobs)
        return [{r["id"]: damage(job, r) or {"output": json.dumps(r["expected"]), "latency_ms": 100.0, "completion_tokens": 20,
                                             "cached_tokens": 9} for r in job["rows"]} for job in jobs]
    return run


def bad(row):
    return {"output": "x", "latency_ms": 100.0, "completion_tokens": 20}


def test_no_path_or_no_usable_cell_ends_with_no_go():
    report = ex.experiment(fake_run(lambda job, r: {"failed": "HTTP 400 | x"}))
    assert report["overall"] == "NO-GO" and not report["cells"] and "NO-GO" in ex.markdown(report)
    report = ex.experiment(fake_run(lambda job, r: bad(r) if len(job["rows"]) == 100 else None))
    assert report["overall"] == "NO-GO" and len(report["cells"]) == 9 and report["choice"] is None and ex.markdown(report)


def test_one_good_variant_removed_is_tried_again_on_offline100():
    for second_is_bad, want in ((False, "GO"), (True, "ADJUST")):
        seen = []

        def damage(job, r, second_is_bad=second_is_bad):
            if "UD-Q8" in job["model"] and ("-smoke-" in job["id"] or second_is_bad):
                return bad(r)

        report = ex.experiment(fake_run(damage, seen))
        assert sum("-offline100-" in j["id"] for j in seen) == 2
        assert report["criteria"][-1][2] == want and "offline100" in ex.markdown(report)


def test_unstable_reruns_are_measured_again_without_the_cache():
    def damage(job, r):
        cached = job["config"]["request"].get("cache_prompt", True)
        if "-smoke-rerun-" in job["id"] and cached and r["id"] in {x["id"] for x in SMOKE[:3]}:
            return bad(r)

    seen = []
    report = ex.experiment(fake_run(damage, seen))
    assert report["changed"] == 0.03 and report["changed_no_cache"] == 0 and report["criteria"][2][2] == "ADJUST"
    assert sum(j["config"]["request"].get("cache_prompt") is False for j in seen) == 2


def test_full_run_with_fake_servers_then_resume_then_analyze(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_BROKEN", "Qwen3-1.7B-Q4_K_M.gguf")
    env = {"build": "b1", "gpus": ["fake"], "llama_cpp": phase0.LLAMA}

    def play(name, previous, elapsed0=0.0):
        work = tmp_path / "input" / name
        work.mkdir(parents=True)
        pipeline = lambda s, c, t: ex.pipeline(s, c, t, get_model=lambda n, _: n)  # noqa: E731
        phase0.main(FAKE, env, tmp_path, work, previous, pipeline=pipeline, elapsed0=elapsed0)
        return work, json.loads((work / "progress.json").read_text("utf-8"))

    late, progress = play("late", None, session.STOP - 300)  # no time to start a server
    assert not progress["finished"] and progress["left"] == 9
    one, progress = play("one", late)
    assert progress["finished"] and progress["error"] is None, phase0.message(one)
    assert phase0.previous_output(tmp_path / "input") == one

    report, text, unfinished = analyze_phase0.analyze(one / "results.zip")
    assert not unfinished and (one / "logs" / "report.md").read_text("utf-8") in text
    assert {p["path"]: p["valid"] for p in report["probes"] if p["model"] == Q8} == {
        "chat-schema": 0, "completion-schema": 5, "chat-free": 5}
    assert all("ServerDied" in p["reason"] for p in report["probes"] if "1.7B" in p["model"])  # recorded and skipped
    assert len(report["cells"]) == 6 and (report["choice"]["model"], report["choice"]["path"]) == (Q8, "completion-schema")
    decisions = {n: v["verdict"]["decision"] for n, v in report["variants"].items()}
    assert [decisions[n] for n in ex.GOOD] == ["PROMOTE"] * 3
    assert [decisions[n] for n in ex.BAD] == ["ROLLBACK"] * 6 and report["overall"] == "GO"

    two, progress = play("two", one)
    assert progress["finished"] and not progress["progressed"]
