"""Six incident drills. One definition of each (what is broken, when, what must follow) and two ways to run them:

python scripts/drill.py local     # plain processes with stand-in model servers
python scripts/drill.py compose   # the Compose stack with stand-in model servers, as CI runs it

kaggle/src/drills.py runs the same drills as processes with real models. Traffic is simulated everywhere.
"""

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import traceback
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import demo

from lrg.core.config import load_release
from lrg.core.gate import _p95
from lrg.run.runner import load_split
from lrg.serve.local import _traffic
from lrg.serve.store import Store

ROOT = Path(__file__).resolve().parents[1]
STABLE = "releases/massive-json/stable.toml"
RERUN = "ops/drill/stable-rerun.toml"
BAD_HALF = "releases/massive-json/bad-half-labels.toml"
OVERRIDE = "ops/drill/compose.yml"
FACTOR = 3  # how much slower the slow canary is
PAUSE_S = "2"  # between pauses; production waits controller.PAUSE_S
FAKE_MS = 20  # what a stand-in server takes to answer, so that a drill has time to act


@dataclass(frozen=True)
class Drill:
    name: str
    title: str
    canary: str
    expect: tuple[str, ...]  # the decisions that pass
    reason: str | None = None
    injected: str = "nothing but the canary release itself"
    slow: bool = False
    when: Callable[[dict | None], bool] | None = None  # what `status` must show before `act`
    act: Callable | None = None  # act(driver)
    check: Callable[[dict], list[str]] = lambda facts: []

    def problems(self, facts: dict) -> list[str]:
        found = []
        if facts["decision"] not in self.expect:
            found.append(f"expected {' or '.join(self.expect)}, got {facts['decision']} {facts['reasons']}")
        elif self.reason and self.reason not in facts["reasons"]:
            found.append(f"expected the reason {self.reason}, got {facts['reasons']}")
        if facts["decision"] == "ROLLBACK" and not facts["rollback_verified"]:
            found.append("the rollback was not confirmed through the gateway")
        if self.act and facts["acted_at"] is None:
            found.append("the rollout ended before the drill could act")
        return found + self.check(facts)


def at(look: int, asked: int) -> Callable[[dict | None], bool]:
    """The rollout is at `look`, with traffic on the canary and `asked` of its probes answered."""

    def when(status):
        rollout = status and status.get("rollout")
        if not rollout or rollout["status"] != "active" or rollout["look"] != look:
            return False
        return bool(status["weight"]) and status["probes"]["canary"] >= asked

    return when


def still_200(facts):
    failed = facts["probe_errors"]["canary"] + facts["live_failed"]["canary"]
    return [f"{failed} calls to the canary failed, it must answer 200 and still be worse"] if failed else []


def no_user_errors(facts):
    sent, failed = facts["traffic"]["sent"], facts["traffic"]["failed"]
    return [] if sent and not failed else [f"{failed} of {sent} user requests failed"]


def dead_canary(facts):
    reached = facts["live_failed"]["canary"]
    return no_user_errors(facts) + ([] if reached else ["no user request reached the dead canary"])


def resumed(facts):
    kinds = [e["kind"] for e in facts["events"]]
    looks = [e["data"]["look"] for e in facts["events"] if e["kind"] == "look"]
    found = []
    if kinds.count("start") != 1:
        found.append("the rollout was started again")
    if looks != list(range(1, len(looks) + 1)) or len(looks) < 2:
        found.append(f"looks judged: {looks}, each must be judged once and look 2 after the restart")
    # a restarted controller takes the canary off (weight 0) and gives the weight of look 2 back
    between, seen = [], 0
    for event in facts["events"]:
        if event["kind"] == "look":
            seen += 1
        elif seen == 1 and event["kind"] == "advance" and event["data"]["look"] == 2:
            between.append(event["data"]["weight"])
    if 0 not in between or 50 not in between[between.index(0) :]:
        found.append(f"weights at look 2: {between}, expected 0 and then 50 after the restart")
    return found


def kill_both(driver):
    driver.kill("stable")  # first: a dead canary next to a live stable would be a rollback
    driver.kill("canary")


DRILLS = (
    Drill("half-labels", "Broken release with half of the labels, every call still 200", BAD_HALF,
          ("ROLLBACK",), "worse:intent", check=still_200),
    Drill("kill-canary", "The canary's model server is killed at 50%", RERUN, ("ROLLBACK",), "canary_down",
          injected="the canary's model server is killed during look 2", when=at(2, 320),
          act=lambda driver: driver.kill("canary"), check=dead_canary),
    Drill("slow-canary", "The canary is 3 times slower", RERUN, ("ROLLBACK",), "latency_up", slow=True,
          injected=f"a proxy in front of the canary's server waits {FACTOR - 1}x the time the server reported "
                   "and adds what it waited to timings.predicted_ms; contract and thresholds are unchanged"),
    Drill("kill-both", "Both model servers are killed", RERUN, ("PAUSE",),
          injected=f"both model servers are killed during look 1; the wait between pauses is {PAUSE_S} s",
          when=at(1, 20), act=kill_both),
    Drill("restart-controller", "The controller is killed and started again in the middle of look 2", RERUN,
          ("PROMOTE", "HOLD", "ROLLBACK"), injected="the controller is killed during look 2 and started again",
          when=at(2, 400), act=lambda driver: driver.restart_controller(), check=resumed),
    Drill("bad-calendar", "Only the calendar group is broken", "releases/massive-json/bad-calendar.toml",
          ("HOLD", "ROLLBACK")),
)  # fmt: skip


# --- drivers: start(drill), url, status(), poll(), kill(side), restart_controller(), snapshot(path), stop()
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Proc:
    def __init__(self, args, log: Path, *, cwd=None, env=None, url=""):
        self.url, self.log = url, log.open("ab")
        self.process = subprocess.Popen(args, cwd=cwd, env=env, stdout=self.log, stderr=self.log)

    def healthy(self, path="/health", timeout=120):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self.process.poll() is None:
            try:
                urllib.request.urlopen(self.url + path, timeout=2).close()
                return self
            except OSError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError(f"{self.url} did not come up, see {self.log.name}")

    def stop(self):
        self.process.kill()
        self.process.wait(10)
        self.log.close()


def fake_server(root: Path, ms: float):
    def start(side, release, port, log):
        args = [sys.executable, str(root / "tests/fakes/llama.py"), "-m", release.model["file"]]
        args += ["--host", "127.0.0.1", "--port", str(port), "--ms", str(ms)]
        return Proc(args, log, url=f"http://127.0.0.1:{port}").healthy()

    return start


class Processes:
    """server(side, release, port, log) starts one model server: it has .url, .process and .stop()."""

    def __init__(self, work: Path, server, *, root=ROOT, register=lambda process: None):
        self.work, self.server, self.root, self.register = work, server, root, register
        self.url, self.db = "", work / "store.sqlite"
        self.started, self.servers = [], {}

    def _keep(self, process):
        self.started.append(process)
        self.register(process)
        return process

    def _env(self):
        path = os.pathsep.join(filter(None, [str(self.root / "src"), os.environ.get("PYTHONPATH")]))
        return {**os.environ, "PYTHONPATH": path, "PYTHONUTF8": "1", "DRILL_PAUSE_S": PAUSE_S}

    def _spawn(self, name, args, url=""):
        log = self.work / f"{self.name}-{name}.log"
        return self._keep(Proc([sys.executable, *args], log, cwd=self.root, env=self._env(), url=url))

    def start(self, drill):
        self.name = drill.name
        self.work.mkdir(parents=True, exist_ok=True)
        for old in self.work.glob("store.sqlite*"):
            old.unlink()
        releases = {"stable": STABLE, "canary": drill.canary}
        urls = {}
        for side, path in releases.items():
            release = load_release(self.root / path)
            log = self.work / f"{drill.name}-{side}.log"
            self.servers[side] = self._keep(self.server(side, release, free_port(), log))
            urls[side] = self.servers[side].url
        if drill.slow:
            port = free_port()
            args = [str(self.root / "scripts/slow.py"), "--upstream", urls["canary"], "--factor", str(FACTOR)]
            urls["canary"] = f"http://127.0.0.1:{port}"
            self._spawn("slow", [*args, "--port", str(port)], urls["canary"]).healthy()
        self.pair = []
        for side, path in releases.items():
            self.pair += [f"--{side}", path, f"--{side}-url", urls[side]]
        port = free_port()
        self.url = f"http://127.0.0.1:{port}"
        args = ["-c", "from lrg.cli import main; main()", "gateway", "--db", str(self.db), "--port", str(port)]
        self._spawn("gateway", [*args, *self.pair], self.url).healthy("/healthz")
        self._start_controller()

    def _start_controller(self):
        args = [str(self.root / "scripts/drill_controller.py"), "canary", "start", "--db", str(self.db)]
        self.controller = self._spawn("controller", [*args, "--gateway-url", self.url, *self.pair])

    def status(self):
        args = [sys.executable, "-c", "from lrg.cli import main; main()", "canary", "status", "--db", str(self.db)]
        out = subprocess.run(args, cwd=self.root, env=self._env(), capture_output=True, text=True, encoding="utf-8")
        return None if out.returncode else json.loads(out.stdout)

    def poll(self):
        return self.controller.process.poll()

    def kill(self, side):
        self.servers[side].process.kill()
        self.servers[side].process.wait(10)

    def restart_controller(self):
        self.controller.stop()
        self._start_controller()

    def snapshot(self, path):
        source, copy = sqlite3.connect(self.db), sqlite3.connect(path)
        try:
            source.backup(copy)  # also what is still in the WAL
        finally:
            source.close()
            copy.close()

    def stop(self):
        while self.started:
            self.started.pop().stop()


class Compose:
    url = demo.GATEWAY
    COMMAND = ["docker", "compose", "-f", "compose.yml", "-f", OVERRIDE, "--profile", "fake"]

    def __init__(self, sh=demo.sh):
        self.sh, self.env = sh, dict(os.environ)

    def _run(self, *args):
        return self.sh([*self.COMMAND, *args], self.env)

    def start(self, drill):
        canary_url = "http://slow-canary:8080" if drill.slow else "http://llama-canary:8080"
        self.env = {**os.environ, "CANARY_RELEASE": drill.canary, "CANARY_URL": canary_url}
        self._run("down", "-v")
        self._run("build", "gateway")  # every service of ours runs this one image
        self._run("up", "-d", "--wait", "slow-canary")  # and the fake canary behind it
        self._run("up", "-d", "gateway", "controller", "fake-stable", "fake-canary")
        self.controller = self._run("ps", "-a", "-q", "controller").strip()

    def status(self):
        try:
            return json.loads(self._run("exec", "-T", "gateway", "lrg", "canary", "status", "--db", "/state/lrg.db"))
        except subprocess.CalledProcessError:
            return None

    def poll(self):
        args = ["docker", "inspect", "-f", "{{.State.Status}} {{.State.ExitCode}}", self.controller]
        state, code = self.sh(args, self.env).split()
        return int(code) if state == "exited" else None

    def kill(self, side):
        self._run("kill", f"fake-{side}")

    def restart_controller(self):
        self._run("kill", "controller")
        self._run("start", "controller")

    def snapshot(self, path):
        backup = "import sqlite3; sqlite3.connect('/state/lrg.db').backup(sqlite3.connect('/tmp/copy.db'))"
        self._run("exec", "-T", "gateway", "python", "-c", backup)
        self._run("cp", "gateway:/tmp/copy.db", str(path))

    def stop(self):
        try:
            print(self._run("logs", "--no-color", "--tail", "20"), flush=True)
        finally:
            self._run("down", "-v")


# --- one drill
def p95_note(drill):
    if not drill.slow:
        return {}
    return {"latency_p95_note": "the canary's p95 includes the injected wait of the proxy, it is not the model's own"}


def release_facts(path, release_id):
    r = load_release(ROOT / path)
    return {"release_id": release_id, "name": r.name, "model": r.model, "prompt": r.prompt, "sampling": r.sampling,
            "server": r.server}  # fmt: skip


def analyse(drill, store, code, traffic, acted_at, models):
    """The summary of one drill, from what the store holds. Raises when no verdict was reached."""
    rollout = store.rollout()
    if rollout is None:
        raise RuntimeError(f"the controller exited with {code} before a rollout started")
    rid = rollout["id"]
    events = [e for e in store.events() if e["rollout_id"] == rid]

    def of(kind):
        return [{"at": e["at"], **e["data"]} for e in events if e["kind"] == kind]

    waits = [e["kind"] for e in events if e["kind"] in ("pause", "resume")]
    if rollout["status"] != "active":
        decision, reasons = rollout["status"], of("finish")[-1]["reasons"]
    elif code == 2 and waits[-1:] == ["pause"]:
        decision, reasons = "PAUSE", []
    else:
        raise RuntimeError(f"the controller exited with {code} and the rollout is still active")

    ids = {side: rollout[f"{side}_id"] for side in ("stable", "canary")}
    probes = {side: list(store.probes(rid, side).values()) for side in ids}
    counts = store.request_counts(rid)
    rollback = of("rollback_check")
    facts = {
        "decision": decision,
        "reasons": reasons,
        "rollback_verified": rollback[-1]["verified"] if rollback else None,
        "traffic": traffic,
        "probe_errors": {side: sum(bool(r.error) for r in rows) for side, rows in probes.items()},
        "live_failed": {side: sum(failed for _, failed in store.live(rid, i)) for side, i in ids.items()},
        "events": events,
        "acted_at": acted_at,
    }
    problems = drill.problems(facts)
    latencies = {side: [r.latency_ms for r in rows if r.latency_ms is not None] for side, rows in probes.items()}
    note = "stand-in model server: this tests the drill itself, its numbers are not a measurement"
    return {
        "drill": drill.name,
        "title": drill.title,
        "models": "real" if models == "real" else note,
        "injected": drill.injected,
        "expected": {"decision": list(drill.expect), "reason": drill.reason},
        "actual": {"decision": decision, "reasons": reasons, "controller_exit_code": code},
        "as_expected": not problems,
        "problems": problems,
        "acted_at": acted_at,
        "releases": {
            "stable": release_facts(STABLE, ids["stable"]),
            "canary": release_facts(drill.canary, ids["canary"]),
        },
        "looks": of("look"),
        "live_checks_simulated": of("live_check"),
        "pauses": of("pause"),
        "rollback": rollback[-1] if rollback else None,
        "probes_answered": {s: {"asked": len(rows), "errors": facts["probe_errors"][s]} for s, rows in probes.items()},
        "latency_p95_ms_probes": {side: _p95(v) if v else None for side, v in latencies.items()},
        **p95_note(drill),
        "live_requests_simulated": {
            side: {**dict(zip(("n", "bad"), counts.get(i, (0, 0)), strict=True)), "failed": facts["live_failed"][side]}
            for side, i in ids.items()
        },
        "traffic": {"label": "simulated", "how": "closed loop, one virtual user, smoke inputs, through the gateway",
                    **traffic},
    }  # fmt: skip


def run_drill(drill, driver, out: Path, inputs, *, models: str, timeout=3600, poll=0.2) -> dict:
    """Run one drill, check it, and write <name>.summary.json, .events.json and .store.sqlite into out."""
    out.mkdir(parents=True, exist_ok=True)
    database = out / f"{drill.name}.store.sqlite"
    database.unlink(missing_ok=True)
    began, acted_at = time.monotonic(), None
    try:
        driver.start(drill)
        with _traffic(driver.url, inputs) as traffic:
            while (code := driver.poll()) is None:
                if time.monotonic() - began > timeout:
                    raise RuntimeError(f"{drill.name}: no verdict after {timeout} s")
                if drill.act and drill.when and acted_at is None:
                    status = driver.status()
                    if drill.when(status):
                        acted_at = {"utc": datetime.now(UTC).isoformat(timespec="milliseconds"), **status}
                        drill.act(driver)
                time.sleep(poll)
        driver.snapshot(database)
    finally:
        driver.stop()
    store = Store(database)
    try:
        summary = analyse(drill, store, code, traffic, acted_at, models)
        events = store.events()
    finally:
        store.close()
    summary = {
        **summary,
        "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "duration_s": round(time.monotonic() - began),
    }
    for suffix, data in (("summary", summary), ("events", events)):
        (out / f"{drill.name}.{suffix}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the incident drills with stand-in model servers.")
    parser.add_argument("driver", choices=("local", "compose"))
    parser.add_argument("names", nargs="*", help=f"default: all of {', '.join(d.name for d in DRILLS)}")
    parser.add_argument("--out", type=Path, default=ROOT / "runs" / "drill-fake")
    args = parser.parse_args(argv)
    if unknown := set(args.names) - {d.name for d in DRILLS}:
        parser.error(f"unknown drills: {', '.join(sorted(unknown))}")
    inputs = [i["input"] for i in load_split("smoke", ROOT)]
    out = args.out.resolve()
    failed = []
    for drill in DRILLS:
        if args.names and drill.name not in args.names:
            continue
        driver = Compose() if args.driver == "compose" else Processes(out / "work", fake_server(ROOT, FAKE_MS))
        try:
            summary = run_drill(drill, driver, out, inputs, models="fake")
        except Exception:  # the other drills still run
            traceback.print_exc()
            failed.append(drill.name)
            continue
        actual = summary["actual"]
        print(f"{drill.name}: {actual['decision']} {actual['reasons']} ({summary['duration_s']} s, model giả, "
              f"traffic mô phỏng) {'; '.join(summary['problems']) or 'đúng kỳ vọng'}", flush=True)  # fmt: skip
        if not summary["as_expected"]:
            failed.append(drill.name)
    print(f"diễn tập không đạt: {', '.join(failed)}" if failed else "mọi bài diễn tập đạt")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
