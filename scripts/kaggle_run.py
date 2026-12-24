"""Run kaggle/<name>.ipynb on Kaggle until every job is done: python scripts/kaggle_run.py phase0

Two notebooks take turns, <name>-a and <name>-b, and each one mounts the output of the other.
All state is on Kaggle, so running this again follows the session in progress.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
POLL = 60
MAX_SESSIONS = 4
# shortcut: fixed minimum; Kaggle cuts a session that runs out, raise it when a phase needs longer sessions
MIN_QUOTA = 2.0  # GPU hours
ACTIVE = ("QUEUED", "RUNNING", "NEW_SCRIPT", "CANCEL_REQUESTED")


def kaggle(*args):
    r = subprocess.run(["uvx", "kaggle", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def must(*args):
    code, out = kaggle(*args)
    if code:
        raise SystemExit(f"kaggle {' '.join(args)}: {out}")
    return out


def status(kernel, tries=10):
    """COMPLETE, RUNNING, ERROR...; None when the notebook does not exist yet."""
    for _ in range(tries):
        code, out = kaggle("kernels", "status", kernel)
        if found := re.search(r'has status "(?:\w+\.)?(\w+)"', out):
            return found[1].upper()
        if code and "Cannot access kernel" in out:
            return None
        time.sleep(POLL)
    raise SystemExit(f"no status for {kernel}: {out}")  # never guess: a wrong guess pushes twice


def fetch(kernel, folder):
    """Download the results and the log; returns progress.json or None."""
    with tempfile.TemporaryDirectory() as tmp:
        must("kernels", "output", kernel, "-p", tmp, "-o", "-q", "--file-pattern", r"^(results\.zip|progress\.json)$")
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(tmp, folder)
    path = folder / "progress.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def check_quota():
    out = must("quota", "-v")
    found = re.search(r"^GPU,[^,]*,([\d.]+)h,[^,]*,(\S+)", out, re.M)
    if not found:
        raise SystemExit(f"cannot read the GPU quota, nothing pushed: {out}")
    if float(found[1]) < MIN_QUOTA:
        raise SystemExit(f"GPU quota too low: {found[1]} h left, need {MIN_QUOTA} h. Run this again after {found[2]}")


def push(name, slot, owner, previous):
    kernel = f"{owner}/lrg-{name}-{slot}"
    meta = {
        "id": kernel, "title": f"lrg {name} {slot}", "code_file": f"{name}.ipynb", "language": "python",
        "kernel_type": "notebook", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "kernel_sources": [f"{owner}/lrg-{name}-{previous}"] if previous else [],
    }
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(ROOT / "kaggle" / f"{name}.ipynb", tmp)
        (Path(tmp) / "kernel-metadata.json").write_text(json.dumps(meta), encoding="utf-8")
        out = must("kernels", "push", "-p", tmp, "--accelerator", "NvidiaTeslaT4")
    print(out.strip(), flush=True)
    if "successfully pushed" not in out or "not valid" in out:
        raise SystemExit(f"push failed or lost its input: {out}")
    version = re.search(r"version (\d+)", out)[1]
    return f"{kernel}/{version}"  # without it, the previous version's COMPLETE could be read


def run(name):
    owner = re.search(r"username: (\S+)", must("config", "view"))[1]
    kernels = {slot: f"{owner}/lrg-{name}-{slot}" for slot in "ab"}
    folders = {slot: RUNS / name / slot for slot in "ab"}
    states = {slot: status(k) for slot, k in kernels.items()}
    progress = {s: fetch(kernels[s], folders[s]) for s, state in states.items() if state == "COMPLETE"}
    current = next((s for s, state in states.items() if state in ACTIVE), None)
    build_id = json.loads((ROOT / "kaggle" / f"{name}.ipynb").read_text(encoding="utf-8"))["metadata"]["lrg_build"]
    watched = False  # did this process see the last session end?
    while True:
        if current is None:
            done = {s: p for s, p in progress.items() if p}
            latest = max(done, key=lambda s: done[s]["session"], default=None)
            if latest and done[latest]["build"] == build_id:
                p = done[latest]
                if p["finished"]:
                    print(f"XONG TẤT CẢ: {folders[latest] / 'results.zip'}")
                    return
                if p["error"]:
                    print(f"notebook error, see {folders[latest]}:\n{p['error']}", flush=True)
                    if watched:
                        raise SystemExit("fix it, or run this script again to retry")
                elif not p["progressed"]:
                    raise SystemExit(f"session {p['session']} made no progress, {p['left']} jobs left: {p['warnings']}")
                if p["streak"] >= MAX_SESSIONS:
                    raise SystemExit(f"{p['streak']} sessions in a row, {p['left']} jobs left; stopping")
                print(f"session {p['session']}: CÒN {p['left']} VIỆC", flush=True)
            current = "b" if latest == "a" else "a"
            check_quota()
            kernels[current] = push(name, current, owner, latest)
        while (state := status(kernels[current])) in ACTIVE:
            time.sleep(POLL)
        if state != "COMPLETE":
            folders[current].mkdir(parents=True, exist_ok=True)
            log = folders[current] / "error.log"
            log.write_text(kaggle("kernels", "logs", kernels[current])[1], encoding="utf-8")
            raise SystemExit(f"{kernels[current]} ended with {state}, log: {log}")
        progress[current] = fetch(kernels[current], folders[current])
        if not progress[current]:
            raise SystemExit(f"{kernels[current]} has no progress.json, see {folders[current]}")
        current, watched = None, True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2 or not (ROOT / "kaggle" / f"{sys.argv[1]}.ipynb").exists():
        raise SystemExit("usage: kaggle_run.py <notebook name>, for example phase0")
    run(sys.argv[1])
