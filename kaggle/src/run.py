"""Run kaggle/jobs.json on both GPUs, resumable through Session. Kaggle glue only: the calls are in src/lrg/run."""

import hashlib
import http.client
import json
import socket
import threading
import time
from collections import namedtuple
from pathlib import Path

import build_data
import fetch_model
from lrg.core.config import load_release, release_id
from lrg.run.client import WARM_UP, chat
from lrg.run.prompt import build_request
from lrg.run.runner import load_examples, load_split, result_row
from lrg.run.server import Server, ServerDied
from phase0 import LLAMA, on_both_gpus, server_env
from session import Stop

ROOT = Path(__file__).resolve().parents[2]  # same layout here and on Kaggle
MAX_TIMEOUTS = 3  # in a row: the server is hung
DOWNLOAD_LOCK = threading.Lock()  # both GPU workers may want the same file


class Refused(ServerDied):
    """The server never came up, or answers no request at all: what a broken configuration looks like."""


Job = namedtuple("Job", "id spec release release_id items bodies")


def part(spec):
    return spec["split"] + ("-rerun" if spec.get("rerun") else "")


def load_jobs(root=ROOT):
    return json.loads((root / "kaggle" / "jobs.json").read_text(encoding="utf-8"))


def plan(specs, root=ROOT):
    """Everything each job will send. The id also hashes the bodies, so changed code or data is a new job."""
    jobs = []
    for spec in specs:
        release = load_release(root / spec["release"])
        examples, items = load_examples(release, root), load_split(spec["split"], root)
        bodies = {i["id"]: build_request(release, i, examples, root) for i in items}
        sent = hashlib.sha256(json.dumps(bodies, ensure_ascii=False).encode()).hexdigest()[:8]
        rid = release_id(release, root)
        job_id = f"{rid}-{part(spec)}-{release.model['sha256'][:12]}-{LLAMA}-{sent}"
        jobs.append(Job(job_id, spec, release, rid, items, bodies))
    return jobs


def build_splits(specs, root, tries=3):
    """The notebook carries no data: build_data.py downloads it and checks every hash."""
    if all((root / "data" / "splits" / f"{name}.jsonl").exists() for name in {"examples", *(s["split"] for s in specs)}):
        return
    socket.setdefaulttimeout(120)  # data.fetch sets none, and a hung download would burn the whole session
    for attempt in range(tries):
        try:
            return build_data.main()
        except (OSError, http.client.HTTPException) as e:  # the second: a download cut short
            if attempt == tries - 1:
                raise
            print(f"build_data: {e!r}, trying again", flush=True)
            time.sleep(30)


def phase0_differences(rows, root=ROOT):
    """Ids whose output is not the one Phase 0 got from the same request."""
    expected = json.loads((root / "kaggle" / "phase0_smoke.json").read_text(encoding="utf-8"))
    got = {r["id"]: r.get("output") for r in rows}
    return [i for i in expected.keys() | got.keys() if expected.get(i) != got.get(i)]


def refuses(reply):
    return reply.get("error", "").startswith(("rejected", "HTTP"))


def measure(session, command, temp, job, gpu, fetch):
    """One job on a server of its own."""
    if session.is_done(job.id):
        return
    with DOWNLOAD_LOCK:
        fetch(job.release.model, temp / "models")
    # shortcut: fixed 900 s guess for start and warm-up (Phase 0 measured up to 262 s)
    if not session.can_start(900):
        raise Stop
    print(f"{job.id}: {job.spec['release']} {part(job.spec)} on GPU {gpu}", flush=True)
    server = Server(job.release, 8081 + gpu, command=command, models=temp / "models",
                    env=server_env(command, gpu), log=session.logs / f"{job.id}.log")
    session.add_server(server)
    timeouts = 0

    def call(item):
        nonlocal timeouts
        reply = chat(server.url, job.bodies[item["id"]])
        timeouts = timeouts + 1 if reply.get("error") == "timeout" else 0
        if "error" in reply and (timeouts == MAX_TIMEOUTS or not server.alive()):
            raise ServerDied(f"{server.url}: {reply['error']}")
        row = {**result_row(job.release, job.release_id, item, reply), "gpu": gpu, "session": session.number}
        # the same request is refused again: final now, not after one more session
        return {**row, "attempt": 2} if reply.get("error", "").startswith("rejected") else row

    try:
        try:
            server.wait()
        except ServerDied as e:
            raise Refused(str(e)) from e
        # not recorded: fills the prompt cache
        reply = chat(server.url, job.bodies[job.items[0]["id"]], WARM_UP)
        if "error" in reply and not server.alive():  # it was healthy, and the first request killed it
            raise Refused(f"{server.url}: {reply['error']}")
        if refuses(reply) and refuses(chat(server.url, job.bodies[job.items[-1]["id"]], WARM_UP)):
            raise Refused(f"{server.url}: {reply['error']}")  # e.g. a chat template that cannot be rendered
        session.run_job(job.id, job.items, call)
    finally:
        server.stop()


def attempt(session, command, temp, job, gpu, fetch):
    """Two tries. Returns what went wrong when both failed, and leaves the job open; otherwise []."""
    failures = []
    for _ in range(2):
        try:
            measure(session, command, temp, job, gpu, fetch)
            return []
        except (ServerDied, OSError) as e:  # OSError: the model download failed
            failures.append(e)
            print(f"{job.id}: {e!r}", flush=True)
    print(f"{job.id}: left open for the next session", flush=True)
    return failures


def pipeline(session, command, temp, *, root=ROOT, specs=None, fetch=fetch_model.fetch):
    specs = specs or load_jobs(root)
    build_splits(specs, root)
    jobs = plan(specs, root)
    for job in jobs:
        session.plan(job.id, job.items)

    def both(todo):
        on_both_gpus([lambda gpu, job=job: attempt(session, command, temp, job, gpu, fetch) for job in todo])

    checks = [j for j in jobs if (j.spec["release"], part(j.spec)) == ("releases/massive-json/stable.toml", "smoke")]
    both(checks)
    for job in checks:
        if not session.is_done(job.id):  # a timeout or a dead server is not a difference: try again next session
            raise Stop
        if wrong := phase0_differences(session.rows(job.id), root):
            raise RuntimeError(f"DỪNG: {len(wrong)}/100 output khác Phase 0, id: {', '.join(sorted(wrong)[:10])}")
        print("100/100 output giống Phase 0", flush=True)
    both([j for j in jobs if j not in checks])
