"""Two canaries on Kaggle T4 x2: stable against a rerun of itself, then against the half-labels release.

Kaggle glue only: the rollout is src/lrg/serve/local.py. One canary is one Session job with one row, so a canary
that was cut short has no row and starts again from nothing in the next session.
"""

import json
import shutil
import sqlite3
import time
import traceback
from dataclasses import asdict, replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import fetch_model
import run
from lrg.core.config import load_contract, load_release, release_id
from lrg.core.gate import _p95
from lrg.run.runner import load_split
from lrg.serve import local
from lrg.serve.store import Store
from phase0 import LLAMA, server_env
from session import Stop

ROOT = Path(__file__).resolve().parents[2]  # same layout here and on Kaggle
CONTRACT = "contracts/massive-json.toml"
STABLE = "releases/massive-json/stable.toml"
CANARIES = ("rerun", "bad-half-labels")
# shortcut: one hour for a whole canary. 900 probes to both sides at 0.19 s (run.ipynb) is 6 minutes, twice that with
# the traffic, about 45 minutes if every answer ran to 256 tokens; plus the model download and the kernel warm-up
ESTIMATE_S = 3600


def releases(root):
    """(stable, {canary name: release}). release_id covers the name, so the rerun differs from stable in that only:
    same model file, prompt, sampling and server options."""
    stable = load_release(root / STABLE)
    bad = load_release(root / "releases/massive-json/bad-half-labels.toml")
    return stable, {"rerun": replace(stable, name="stable-rerun"), "bad-half-labels": bad}


def p95(values):
    values = [v for v in values if v is not None]
    return _p95(values) if values else None


def export_unfinished(db, out):
    """The store of a canary that reached no decision: its events and probes say why."""
    if not db.exists():
        return
    source, copy = sqlite3.connect(db), sqlite3.connect(out)
    try:
        source.backup(copy)  # also what is still in the WAL
    finally:
        source.close()
        copy.close()


def summarize(store, result, sides):
    """Only what was measured, read back from the store. sides: {"stable": (release id, release), "canary": ...}"""
    rid = result["rollout_id"]
    events = [e for e in store.events() if e["rollout_id"] == rid]

    def of(kind):
        return [{"at": e["at"], **e["data"]} for e in events if e["kind"] == kind]

    probes = {side: [asdict(row) for row in store.probes(rid, side).values()] for side in sides}
    live = store.db.execute("SELECT release_id, latency_ms FROM request WHERE rollout_id = ?", (rid,)).fetchall()
    counts = store.request_counts(rid)
    rollback = of("rollback_check")
    start, finish = (datetime.fromisoformat(of(kind)[-1]["at"]) for kind in ("start", "finish"))
    summary = {
        "decision": result["decision"],
        "reasons": of("finish")[-1]["reasons"],
        "rollout_duration_s": round((finish - start).total_seconds(), 3),
        "releases": {
            side: {"release_id": i, "name": r.name, "model": r.model, "prompt": r.prompt, "sampling": r.sampling,
                   "server": r.server}
            for side, (i, r) in sides.items()
        },
        "looks": of("look"),
        "live_checks_simulated": of("live_check"),
        "pauses": of("pause"),
        "live_requests_simulated": {side: dict(zip(("n", "bad"), counts.get(i, (0, 0)), strict=True))
                          for side, (i, _) in sides.items()},
        "traffic": {"label": "simulated",
                    "how": "closed loop, one virtual user, new X-User-Id per request, smoke inputs, through the gateway",
                    **result["traffic"]},
        "rollback": {
            **rollback[-1],
            "measures": "from the decision to 5 confirmed stable answers through the gateway, asked one after "
                        "another; the time it took to detect the problem is not included",
        } if rollback else None,
        "latency_p95_ms": {
            "probes": {side: p95(r["latency_ms"] for r in rows) for side, rows in probes.items()},
            "live_simulated": {side: p95(ms for r, ms in live if r == i) for side, (i, _) in sides.items()},
        },
        "probes_answered": {side: {"asked": len(rows), "errors": sum(bool(r["error"]) for r in rows)}
                            for side, rows in probes.items()},
    }
    return summary, events, probes


def pipeline(session, command, temp, *, root=ROOT, fetch=fetch_model.fetch):
    run.build_splits([], root)
    contract = load_contract(root / CONTRACT)
    stable, canaries = releases(root)
    probes = [load_split(f"probe{look}", root) for look in (1, 2, 3)]
    inputs = [i["input"] for i in load_split("smoke", root)]
    jobs = {
        name: f"canary-{name}-{release_id(stable, root)}-{release_id(canaries[name], root)}-{LLAMA}-{session.build}"
        for name in CANARIES
    }
    for job in jobs.values():
        session.plan(job, [{"id": "canary"}])

    def one(name):
        release = canaries[name]
        for side in (stable, release):
            fetch(side.model, temp / "models")
        work = temp / "canary" / name
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        with session.lock:  # results of an earlier build must not pass for this run's
            if session.closed:
                raise Stop
            for old in session.out.glob(f"{name}.*"):
                old.unlink()
        try:
            return measure_and_save(name, release, work)
        except BaseException:
            with session.lock:  # after close() the results are packed already
                if not session.closed:
                    export_unfinished(work / "store.sqlite", session.logs / f"canary-{name}-unfinished.sqlite")
            raise

    def measure_and_save(name, release, work):
        start = time.monotonic()
        result = local.run(
            contract, stable, release, probes, work / "store.sqlite", inputs=inputs, root=root, command=command,
            models=temp / "models", envs=[server_env(command, gpu) for gpu in (0, 1)],
            logs=[session.logs / f"canary-{name}-{side}.log" for side in ("stable", "canary")],
            on_server=session.add_server,
        )
        if result["decision"] == "PAUSE":
            raise RuntimeError("the canary stayed paused, the infrastructure is not healthy")
        sides = {"stable": (release_id(stable, root), stable), "canary": (release_id(release, root), release)}
        store = Store(work / "store.sqlite")
        try:
            summary, events, answers = summarize(store, result, sides)
        finally:
            store.close()  # the last connection: the WAL goes into the file that is copied below
        env = json.loads((session.work / "env.json").read_text(encoding="utf-8")) if (session.work / "env.json").exists() else {}
        summary = {
            "canary": name,
            "date_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "duration_with_setup_s": round(time.monotonic() - start),
            "environment": {
                **{k: env.get(k) for k in ("gpus", "llama_cpp", "archives")},
                "code_build": session.build,  # hash of every file in the notebook; the git commit is not known there
                "packages": {p: version(p) for p in ("fastapi", "uvicorn", "prometheus-client")},
            },
            **summary,
        }
        with session.lock:  # after close() the results are packed already
            if session.closed:
                raise Stop
            for suffix, data in (("summary", summary), ("events", events), ("probes", answers)):
                text = json.dumps(data, ensure_ascii=False, indent=1)
                (session.out / f"{name}.{suffix}.json").write_text(text, encoding="utf-8")
            shutil.copy(work / "store.sqlite", session.out / f"{name}.store.sqlite")
        print(f"canary {name}: {summary['decision']} {summary['reasons']}, rollback: {summary['rollback']}", flush=True)
        return {k: summary[k] for k in ("decision", "reasons", "duration_with_setup_s")}

    def call(name):
        def measure(row):
            try:
                return one(name)
            except (OSError, ValueError, KeyError) as e:  # run_job would store these as a result
                raise RuntimeError(f"{type(e).__name__}: {e}") from e

        return measure

    for name, job in jobs.items():
        for attempt in (1, 2):
            if session.is_done(job):
                break
            if not session.can_start(ESTIMATE_S):
                raise Stop
            try:
                session.run_job(job, [{"id": "canary"}], call(name))
            except Stop:
                raise
            except Exception as e:  # left open: the other canary still runs, and the next session tries again
                traceback.print_exc()
                session.warnings.append(f"canary {name}, attempt {attempt}: {e!r}")
