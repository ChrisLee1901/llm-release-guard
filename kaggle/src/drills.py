"""The six incident drills on Kaggle T4 x2, with real models. Kaggle glue only: the drills are in scripts/drill.py.

One drill is one Session job with one row, so a drill that was cut short has no row and starts again from nothing in
the next session. A verdict other than the expected one is a result, recorded as it is. Left open: a drill that reached no
verdict, was paused without meaning to be, or ended before it could act.
"""

import json
import shutil
import traceback
from importlib.metadata import version
from pathlib import Path

import drill
import fetch_model
import run
from canary import export_unfinished
from lrg.core.config import load_release, release_id
from lrg.run.runner import load_split
from lrg.run.server import Server
from phase0 import LLAMA, server_env
from session import Stop

ROOT = Path(__file__).resolve().parents[2]  # same layout here and on Kaggle
# shortcut: fixed guesses, about twice what each drill should take going by the canary runs (650 s for all three
# looks, 180 s for a rollback at look 1); use the measured duration_s of the first run if a session gets tight
ESTIMATES = {"half-labels": 900, "kill-canary": 1200, "slow-canary": 2400, "kill-both": 900,
             "restart-controller": 1800, "bad-calendar": 1800}


def pipeline(session, command, temp, *, root=ROOT, fetch=fetch_model.fetch):
    run.build_splits([], root)
    inputs = [i["input"] for i in load_split("smoke", root)]
    stable = load_release(root / drill.STABLE)
    jobs = {
        d.name: f"drill-{d.name}-{release_id(stable, root)}-{release_id(load_release(root / d.canary), root)}"
        f"-{LLAMA}-{session.build}"
        for d in drill.DRILLS
    }
    for job in jobs.values():
        session.plan(job, [{"id": "drill"}])

    def real_server(side, release, port, log):
        env = server_env(command, 0 if side == "stable" else 1)
        server = Server(release, port, command=command, models=temp / "models", env=env, log=log)
        try:
            return server.wait()
        except BaseException:  # nobody else knows about it yet
            server.stop()
            raise

    def one(d):
        for release in (stable, load_release(root / d.canary)):
            fetch(release.model, temp / "models")
        work, out = temp / "drill" / d.name, temp / "drill" / f"{d.name}-out"
        for folder in (work, out):
            shutil.rmtree(folder, ignore_errors=True)
        work.mkdir(parents=True)
        with session.lock:  # results of an earlier build must not pass for this run's
            if session.closed:
                raise Stop
            for old in session.out.glob(f"{d.name}.*"):
                old.unlink()
        driver = drill.Processes(work, real_server, root=root, register=session.add_server)
        try:
            summary = drill.run_drill(d, driver, out, inputs, models="real")
            # neither says anything about the release: the infrastructure failed, or the drill did not happen
            if summary["actual"]["decision"] == "PAUSE" and "PAUSE" not in d.expect:
                raise RuntimeError(f"{d.name}: the rollout stayed in PAUSE, the model servers are not healthy")
            if d.act and summary["acted_at"] is None:
                raise RuntimeError(f"{d.name}: the rollout ended before the drill could act")
        except BaseException:
            with session.lock:  # after close() the results are packed already
                if not session.closed:
                    export_unfinished(work / "store.sqlite", session.logs / f"drill-{d.name}-unfinished.sqlite")
            raise
        finally:
            with session.lock:
                if not session.closed:
                    for log in work.glob("*.log"):
                        shutil.copy(log, session.logs / f"drill-{log.name}")
        env_file = session.work / "env.json"
        env = json.loads(env_file.read_text(encoding="utf-8")) if env_file.exists() else {}
        summary = {**summary, "environment": {
            **{k: env.get(k) for k in ("gpus", "llama_cpp", "archives")},
            "code_build": session.build,  # hash of every file in the notebook; the git commit is not known there
            "packages": {p: version(p) for p in ("fastapi", "uvicorn", "prometheus-client")},
        }}
        with session.lock:
            if session.closed:
                raise Stop
            (out / f"{d.name}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), "utf-8")
            for path in out.iterdir():
                shutil.copy(path, session.out / path.name)
        print(f"drill {d.name}: {summary['actual']}, {summary['problems'] or 'as expected'}", flush=True)
        return {k: summary[k] for k in ("actual", "as_expected", "problems")}

    def call(d):
        def measure(row):
            try:
                return one(d)
            except (OSError, ValueError, KeyError) as e:  # run_job would store these as a result
                raise RuntimeError(f"{type(e).__name__}: {e}") from e

        return measure

    for d in drill.DRILLS:
        for attempt in (1, 2):
            if session.is_done(jobs[d.name]):
                break
            if not session.can_start(ESTIMATES[d.name]):
                raise Stop
            try:
                session.run_job(jobs[d.name], [{"id": "drill"}], call(d))
            except Stop:
                raise
            except Exception as e:  # left open: the other drills still run, and the next session tries again
                traceback.print_exc()
                session.warnings.append(f"drill {d.name}, attempt {attempt}: {e!r}")
