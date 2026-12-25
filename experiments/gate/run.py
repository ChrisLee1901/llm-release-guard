"""The experiment of protocol.md on Kaggle T4 x2: every release on its gate and truth rows, then the MASSIVE canaries.

The notebook calls main(). Here: python experiments/gate/run.py <results.zip> says how long the full run will take.
Results are read by experiments/gate/analyze.py; nothing here decides about a release.
"""

import hashlib
import json
import shutil
import sys
import time
import traceback
import zipfile
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[2]  # same layout here and on Kaggle
sys.path[:0] = [str(ROOT / "kaggle/src"), str(ROOT / "scripts"), str(ROOT)]

import fetch_model  # noqa: E402
import phase0  # noqa: E402
import run  # noqa: E402  (kaggle/src/run.py)
from session import END, Stop, session_age  # noqa: E402

from experiments.gate import build_examples  # noqa: E402
from lrg.core.config import load_contract, load_release, release_id  # noqa: E402
from lrg.core.gate import decide  # noqa: E402
from lrg.core.io import pair, read_rows  # noqa: E402
from lrg.run.prompt import build_request  # noqa: E402
from lrg.run.runner import load_examples, load_split, result_row  # noqa: E402
from lrg.serve import local  # noqa: E402
from lrg.serve.store import Store  # noqa: E402

PROBES = ("probe1", "probe2", "probe3")
# shortcut: one hour for a whole canary: 900 questions to both sides is 51 minutes if every answer of the canary ran to
# 512 tokens (protocol.md: 3.2 s) and stable took 0.2 s; a canary that takes longer is cut and starts again
CANARY_S = 3600
# seconds per call and per canary expected in protocol.md
CALL_S = {
    "massive-json": 0.264,
    "massive-intent": 0.172,
    "qa-short-v2": 0.219,
    "summary-free-v2": 0.892,
    "tool-call-v2": 0.782,
}


def load_entries(root=ROOT, pilot=False):
    """One entry per release: splits = [gate rows, truth rows], gpu as in rule 7 of the protocol."""
    entries = json.loads((root / "experiments/gate/jobs.json").read_text(encoding="utf-8"))
    return [e for e in entries if e["pilot"] or not pilot]


def stable_path(contract):
    return f"releases/{contract}/stable.toml"


def canary_id(entry, probes, root):
    """Like the ids of run.plan: another request to either side, another probe or contract is another job."""
    release = load_release(root / entry["release"])
    stable = load_release(root / stable_path(release.contract))
    items = [item for rows in probes for item in rows]
    sent = [[build_request(r, item, load_examples(r, root), root) for item in items] for r in (stable, release)]
    contract = asdict(load_contract(root / f"contracts/{release.contract}.toml"))
    digest = hashlib.sha256(json.dumps([contract, items, sent], ensure_ascii=False).encode()).hexdigest()[:8]
    return f"canary-{release.name}-{release_id(stable, root)}-{entry['release_id']}-{phase0.LLAMA}-{digest}"


def run_canary(session, command, models, entry, work, *, root=ROOT):
    """One canary from start to decision, without traffic. The release goes in whatever the offline gate would say."""
    release = load_release(root / entry["release"])
    stable = load_release(root / stable_path(release.contract))
    start = time.monotonic()
    shutil.rmtree(work, ignore_errors=True)  # what a failed try left
    work.mkdir(parents=True)
    result = local.run(
        load_contract(root / f"contracts/{release.contract}.toml"),
        stable,
        release,
        [load_split(name, root) for name in PROBES],
        work / "store.sqlite",
        inputs=(),
        root=root,
        command=command,
        models=models,
        envs=[phase0.server_env(command, gpu) for gpu in (0, 1)],
        logs=[session.logs / f"canary-{name}.log" for name in (f"{release.contract}-stable", release.name)],
        on_server=session.add_server,
    )
    store = Store(work / "store.sqlite")
    try:
        events = store.events()  # looks, pauses, reasons and the rollback check, with their times
        probes = {s: [asdict(r) for r in store.probes(result["rollout_id"], s).values()] for s in ("stable", "canary")}
    finally:
        store.close()
    print(f"canary {release.name}: {result['decision']}", flush=True)
    return {
        "decision": result["decision"],
        "seconds": round(time.monotonic() - start),  # with the start of both servers
        "session": session.number,
        "events": events,
        "probes": probes,
    }


def pipeline(session, command, temp, *, pilot=False, root=ROOT, entries=None, fetch=fetch_model.fetch):
    # env.json is only of the last session, and rule 7 needs to know what each one ran on
    shutil.copy(session.work / "env.json", session.logs / f"env-{session.number}.json")
    entries = entries or load_entries(root, pilot)
    specs = [{**e, "split": split} for e in entries for split in e["splits"]]
    run.build_splits([*specs, *({"split": name} for name in PROBES)], root)
    if not (root / "experiments/gate/examples").exists():  # too big for the notebook
        build_examples.main()
    print("planning: building every request, about 15 minutes with idle GPUs", flush=True)
    start = time.monotonic()
    jobs = run.plan(specs, root)
    for job in jobs:
        if job.release_id != job.spec["release_id"]:
            raise RuntimeError(f"{job.spec['release']} is {job.release_id}, not {job.spec['release_id']} as registered")
        session.plan(job.id, job.items)
    probes = [load_split(name, root) for name in PROBES]
    canaries = {canary_id(e, probes, root): e for e in entries if e["canary"]}
    print(f"planned {len(jobs)} jobs, {len(canaries)} canaries in {time.monotonic() - start:.0f} s", flush=True)
    # the second row is the one repeat the protocol gives to a canary that ends in PAUSE
    rows = [{"id": "canary"}, {"id": "repeat"}]
    for name in canaries:
        session.plan(name, rows)
    refusals_file = session.out / "refusals.json"

    def refusals():
        """release_id -> sessions in which its server refused twice while the server of stable came up."""
        return json.loads(refusals_file.read_text(encoding="utf-8")) if refusals_file.exists() else {}

    def not_runnable(rid):
        return len(refusals().get(rid, [])) >= 2

    def stable_starts(job):
        """The check that a refusal is about the release and not about the GPU."""
        if not session.can_start(900):
            raise Stop
        stable = load_release(root / stable_path(job.release.contract))
        gpu = job.spec["gpu"]
        try:
            with run.DOWNLOAD_LOCK:
                fetch(stable.model, temp / "models")
            server = run.Server(stable, 8081 + gpu, command=command, models=temp / "models",
                                env=phase0.server_env(command, gpu), log=session.logs / f"{job.id}.log")  # fmt: skip
            session.add_server(server)
            try:
                server.wait()
            finally:
                server.stop()
        except (run.ServerDied, OSError):
            return False
        return True

    def one(job):
        rid = job.release_id
        if session.is_done(job.id) or (session.number in refusals().get(rid, []) and not not_runnable(rid)):
            return
        if not not_runnable(rid):
            failures = run.attempt(session, command, temp, job, job.spec["gpu"], fetch)
            answered = any(session.rows(j.id) for j in jobs if j.release_id == rid)
            refused = failures and all(isinstance(f, run.Refused) for f in failures)
            if not refused or answered or job.release.name == "stable" or not stable_starts(job):
                return
            with session.lock:
                if session.closed:
                    raise Stop
                seen = refusals()
                seen[rid] = [*seen.get(rid, []), session.number]
                refusals_file.write_text(json.dumps(seen), encoding="utf-8")
        if not_runnable(rid):  # rule 5: recorded as errors, so that every gate can still read the file
            reply = {"output": "", "error": "not runnable", "not_runnable": True, "attempt": 2}
            session.run_job(job.id, job.items, lambda item: result_row(job.release, rid, item, reply))

    def on_own_gpu(todo):
        def queue(gpu):
            for job in todo:
                if job.spec["gpu"] == gpu:
                    one(job)

        phase0.on_both_gpus([lambda _, gpu=gpu: queue(gpu) for gpu in (0, 1)])

    on_own_gpu(jobs)

    def paused(job):
        """Stable failed so often that the gate would answer PAUSE, whatever it is compared with."""
        if job.release.name != "stable" or job.spec["split"] != job.spec["splits"][0] or not session.is_done(job.id):
            return False
        answers = read_rows((session.out / f"{job.id}.jsonl").read_text(encoding="utf-8"))
        contract = load_contract(root / f"contracts/{job.release.contract}.toml")
        return decide(contract, pair(answers, answers), stable_id="", candidate_id="").decision == "PAUSE"

    repeats = run.plan([{**job.spec, "rerun": True} for job in jobs if paused(job)], root)
    for job in repeats:
        session.plan(job.id, job.items)
    on_own_gpu(repeats)

    def call(name, entry):
        def measure(row):
            if not_runnable(entry["release_id"]):
                return {"not_runnable": True}
            if row["id"] == "repeat" and session.rows(name)[0]["decision"] != "PAUSE":
                return {"not_needed": True}
            if not session.can_start(CANARY_S):
                raise Stop
            try:
                for path in (stable_path(entry["contract"]), entry["release"]):
                    fetch(load_release(root / path).model, temp / "models")
                return run_canary(session, command, temp / "models", entry, temp / "canary" / name, root=root)
            except (OSError, ValueError, KeyError) as e:  # run_job would store these as a result
                raise RuntimeError(f"{type(e).__name__}: {e}") from e

        return measure

    for name, entry in canaries.items():
        if session.number in refusals().get(entry["release_id"], []) and not not_runnable(entry["release_id"]):
            continue
        for attempt in (1, 2):
            try:
                session.run_job(name, rows, call(name, entry))
                break
            except Stop:
                raise
            except Exception as e:  # left open: the other canaries still run, and the next session tries again
                traceback.print_exc()
                session.warnings.append(f"{name}, attempt {attempt}: {e!r}")


def quota_gap(hours):
    """Seconds to take off a session, so that it ends half an hour before the GPU quota does."""
    return max(0.0, END - (hours * 3600 - 1800))


def main(command, devices, build, protocol, pilot, quota_h):
    env = phase0.environment(devices, build + ("-pilot" if pilot else ""))
    phase0.main(
        command,
        {**env, "protocol_v1": protocol, "pilot": pilot},
        previous=phase0.previous_output(),
        pipeline=lambda *args: pipeline(*args, pilot=pilot),
        elapsed0=session_age() + quota_gap(quota_h),
    )


def forecast(archive, root=ROOT):
    """Session hours of the full run: the latency measured in the archive where there is one, protocol.md elsewhere."""
    entries = load_entries(root)
    contracts = {e["release_id"]: e["contract"] for e in entries if not e["release"].endswith("/stable.toml")}
    measured, canaries = defaultdict(list), []
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            for line in z.read(name).split(b"\n") if name.endswith(".jsonl") else ():
                row = json.loads(line) if line else {}
                if row.get("latency_ms") is not None and row.get("release_id") in contracts:
                    measured[contracts[row["release_id"]]].append(row["latency_ms"] / 1000)
                if asked := len(row.get("probes", {}).get("stable", ())):  # as if it had gone through all three looks
                    canaries.append(row["seconds"] * 900 / asked)
    seconds = {**CALL_S, **{contract: fmean(values) for contract, values in measured.items()}}
    gpus = [0.0, 0.0]
    for e in entries:
        calls = sum(len(load_split(split, root)) for split in e["splits"])
        gpus[e["gpu"]] += (calls * seconds[e["contract"]] + 10 * len(e["splits"])) / 3600
    canary = sum(e["canary"] for e in entries) * (fmean(canaries) if canaries else 650) / 3600
    return {"gpu0": gpus[0], "gpu1": gpus[1], "canaries": canary, "total": max(gpus) + canary + 0.5}


if __name__ == "__main__":
    print(json.dumps(forecast(sys.argv[1]), indent=1))
