"""The six incident drills: their definitions, the slow proxy, and runs against stand-in model servers."""

import json
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import drill
import obs_check
import pytest
import slow
import yaml
from llama import FakeLlama

from lrg.core.config import load_release, release_id
from lrg.run.client import chat
from lrg.run.runner import load_split
from lrg.serve.store import Store

ROOT = Path(__file__).parents[1]
BY_NAME = {d.name: d for d in drill.DRILLS}
INPUTS = [i["input"] for i in load_split("smoke", ROOT)]


def test_the_six_drills_and_their_expected_verdicts():
    assert {n: (d.expect, d.reason) for n, d in BY_NAME.items()} == {
        "half-labels": (("ROLLBACK",), "worse:intent"),
        "kill-canary": (("ROLLBACK",), "canary_down"),
        "slow-canary": (("ROLLBACK",), "latency_up"),
        "kill-both": (("PAUSE",), None),
        "restart-controller": (("PROMOTE", "HOLD", "ROLLBACK"), None),
        "bad-calendar": (("HOLD", "ROLLBACK"), None),
    }
    for d in drill.DRILLS:
        load_release(ROOT / d.canary)


def test_the_rerun_differs_from_stable_in_its_name_only():
    stable = load_release(ROOT / "releases/massive-json/stable.toml")
    rerun = load_release(ROOT / drill.RERUN)
    assert (stable.model, stable.prompt, stable.sampling, stable.server, stable.contract) == (
        rerun.model,
        rerun.prompt,
        rerun.sampling,
        rerun.server,
        rerun.contract,
    )
    assert release_id(stable, ROOT) != release_id(rerun, ROOT)


def facts(**changes):
    base = {
        "decision": "ROLLBACK",
        "reasons": ["canary_down"],
        "rollback_verified": True,
        "traffic": {"sent": 10, "failed": 0},
        "probe_errors": {"stable": 0, "canary": 0},
        "live_failed": {"stable": 0, "canary": 0},
        "events": [],
        "acted_at": {"rollout": {"look": 2}},
    }
    return {**base, **changes}


def test_checks_report_what_is_wrong():
    kill = BY_NAME["kill-canary"]
    lost = facts(live_failed={"stable": 0, "canary": 2})
    assert kill.problems(lost) == []
    assert kill.problems(facts())  # no user request reached the dead canary, so nothing was shown
    facts_kill = lost
    assert kill.problems(dict(facts_kill, traffic={"sent": 10, "failed": 1}))  # the user must get no error
    assert kill.problems(dict(facts_kill, traffic={"sent": 0, "failed": 0}))
    assert kill.problems(dict(facts_kill, acted_at=None))  # the canary was never killed
    assert kill.problems(dict(facts_kill, rollback_verified=False))
    assert kill.problems(dict(facts_kill, reasons=["errors_up"]))
    both = BY_NAME["kill-both"]
    assert both.problems(facts(decision="PAUSE", reasons=[], rollback_verified=None)) == []
    assert both.problems(facts(decision="ROLLBACK"))
    half = BY_NAME["half-labels"]
    good = facts(reasons=["worse:intent"], acted_at=None)
    assert half.problems(good) == []
    assert half.problems({**good, "probe_errors": {"stable": 0, "canary": 3}})  # 200 and still worse
    restart = BY_NAME["restart-controller"]
    start = {"kind": "start", "data": {}}
    first, second, third = ({"kind": "look", "data": {"look": n}} for n in (1, 2, 3))
    off, on = ({"kind": "advance", "data": {"weight": w, "look": 2}} for w in (0, 50))

    def resumed(*events):
        return restart.problems(facts(decision="PROMOTE", events=list(events)))

    assert resumed(start, first, on, off, on, second, third) == []
    assert resumed(start, first, first, on, off, on, second)  # look 1 judged again
    assert resumed(start, start, first, on, off, on, second)
    assert resumed(start, first, on, second, third)  # the controller never took the canary off again
    assert resumed(start, first, on, off, second, third)  # nor gave the weight back
    assert resumed(start, first, off, on, second) == []
    assert resumed(start, off, on, first, second)  # before look 1: not the restart of look 2


def test_the_slow_proxy_waits_and_says_so():
    waits = []
    with FakeLlama(load_split("smoke", ROOT)) as fake, slow.proxy(fake.url, 3, sleep=waits.append) as url:
        urllib.request.urlopen(url + "/health", timeout=5).close()
        reply = chat(url, {"messages": [{"role": "user", "content": INPUTS[0]}]})
    assert waits == [pytest.approx(0.3)]  # twice the 150 ms the server reported
    # the added time is what was really waited, here nothing: the sleep was replaced
    assert 150 <= reply["latency_ms"] < 200


@pytest.mark.parametrize("name", ["kill-canary", "kill-both", "restart-controller"])
def test_a_drill_with_processes(tmp_path, name):
    driver = drill.Processes(tmp_path / "work", drill.fake_server(ROOT, 20), root=ROOT)
    summary = drill.run_drill(BY_NAME[name], driver, tmp_path / "out", INPUTS, models="fake")
    assert summary["as_expected"], summary["problems"]
    assert summary["traffic"]["label"] == "simulated" and "not a measurement" in summary["models"]
    assert json.loads((tmp_path / "out" / f"{name}.summary.json").read_text("utf-8")) == summary
    for side in ("stable", "canary"):
        release = summary["releases"][side]
        assert {"release_id", "name", "model", "prompt", "sampling", "server"} == set(release)
    assert release_id(load_release(ROOT / BY_NAME[name].canary), ROOT) == summary["releases"]["canary"]["release_id"]
    assert datetime.fromisoformat(summary["acted_at"]["utc"]).utcoffset() == timedelta(0)
    assert summary["acted_at"]["rollout"]["look"] in (1, 2)
    assert "latency_p95_note" not in summary
    events = json.loads((tmp_path / "out" / f"{name}.events.json").read_text("utf-8"))
    store = Store(tmp_path / "out" / f"{name}.store.sqlite")
    try:
        assert events == store.events()
    finally:
        store.close()


def test_compose_driver_commands(tmp_path):
    calls = []

    def sh(args, env=None):
        calls.append((args, env))
        if "-q" in args:
            return "abc\n"
        if args[:2] == ["docker", "inspect"]:
            return "exited 2\n"
        return json.dumps({"rollout": {"look": 1}})

    driver = drill.Compose(sh=sh)
    driver.start(BY_NAME["slow-canary"])
    assert driver.status() == {"rollout": {"look": 1}}
    driver.kill("canary")
    driver.restart_controller()
    assert driver.poll() == 2
    driver.stop()
    env = calls[1][1]
    # a clean machine has no image yet, and only the gateway knows how to build it
    assert calls[1][0][-2:] == ["build", "gateway"]
    assert env["CANARY_URL"] == "http://slow-canary:8080"
    assert env["CANARY_RELEASE"] == drill.RERUN
    text = [" ".join(a) for a, _ in calls]
    assert any(t.endswith("kill fake-canary") for t in text)
    assert any(t.endswith("start controller") for t in text)
    assert text[0].endswith("down -v") and any(t.endswith("down -v") for t in text[1:])


def test_the_compose_override():
    base = yaml.safe_load((ROOT / "compose.yml").read_text(encoding="utf-8"))["services"]
    services = yaml.safe_load((ROOT / drill.OVERRIDE).read_text(encoding="utf-8"))["services"]
    assert set(services) - set(base) == {"slow-canary"}
    assert services["slow-canary"]["profiles"] == ["fake"]
    assert not any("ports" in s for s in services.values())
    command = services["controller"]["command"][-1]
    # the same command as in compose.yml, only started through the script that shortens the pause
    original = base["controller"]["command"][-1]
    assert command.split("canary start")[1] == original.split("canary start")[1]
    assert command.startswith("exec python scripts/drill_controller.py canary start")


def test_ci_runs_the_drills_on_pull_requests():
    jobs = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
    for name in ("drill", "dashboard"):
        assert jobs[name]["if"] == "github.event_name == 'pull_request'" and jobs[name]["timeout-minutes"] <= 10
        assert name in jobs["ci-ok"]["needs"]
    halves = jobs["drill"]["strategy"]["matrix"]["drills"]
    assert sorted(" ".join(halves).split()) == sorted(BY_NAME)  # every drill runs in one of the two jobs


def test_prometheus_checks():
    jobs = ("gateway", "llama-stable", "llama-canary")
    targets = [{"labels": {"job": j}, "health": "up" if j == "gateway" else "down"} for j in jobs]
    rules = [{"name": n, "health": "ok"} for n in ("CanaryRemoved", "PausedTooLong", "StableErrors")]
    answers = {"targets": {"data": {"activeTargets": targets}}, "rules": {"data": {"groups": [{"rules": rules}]}}}
    assert obs_check.problems(answers["targets"], answers["rules"], ROOT) == []
    rules[0]["health"] = "err"
    assert obs_check.problems(answers["targets"], answers["rules"], ROOT)
    assert obs_check.problems({"data": {"activeTargets": targets[1:]}}, answers["rules"], ROOT)


def test_ram_is_added_up():
    assert obs_check.mib("12.5MiB / 512MiB") == 12.5
    assert obs_check.mib("1.5GiB / 2GiB") == 1536
    assert obs_check.mib("512KiB / 2GiB") == 0.5


def test_only_the_slow_drill_says_that_its_p95_holds_the_injected_wait():
    assert "injected wait" in drill.p95_note(BY_NAME["slow-canary"])["latency_p95_note"]
    assert drill.p95_note(BY_NAME["kill-canary"]) == {}


def test_the_real_model_job_also_reads_the_servers_metrics():
    workflow = yaml.safe_load((ROOT / ".github/workflows/compose-real.yml").read_text(encoding="utf-8"))
    script = "\n".join(s.get("run", "") for s in workflow["jobs"]["compose-real"]["steps"])
    assert "/metrics" in script and "llama-stable" in script and "llama-canary" in script
