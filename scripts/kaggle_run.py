"""Run kaggle/<name>.ipynb on Kaggle until every job is done: python scripts/kaggle_run.py phase0
The Phase 9 experiment has a pilot of two releases, with notebooks of its own that the full run never mounts:
python scripts/kaggle_run.py experiment --pilot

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
# GPU hours. shortcut: fixed minimum; Kaggle cuts a session that runs out, raise it when a phase needs longer sessions.
# The experiment is told how much is left and stops before that; under 4 h it could not fit the setup and a canary.
MIN_QUOTA = {"experiment": 4.0}
DEFAULT_QUOTA = 2.0
SETTINGS = "PROTOCOL, PILOT, QUOTA_H = "  # the cell of experiment.ipynb that push() fills in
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


def protocol_commit():
    """The commit the tag protocol-v1 points to on GitHub: the protocol must be public before anything runs."""
    ref = "refs/tags/protocol-v1"
    r = subprocess.run(["git", "ls-remote", "origin", ref, ref + "^{}"], cwd=ROOT, capture_output=True, text=True)
    refs = {name: sha for sha, name in (line.split() for line in r.stdout.splitlines())}
    if sha := refs.get(ref + "^{}") or refs.get(ref):  # the first: an annotated tag has a hash of its own
        return sha
    raise SystemExit(f"the tag protocol-v1 is not on origin, nothing pushed. {r.stderr}")


def check_quota(minimum):
    out = must("quota", "-v")
    found = re.search(r"^GPU,[^,]*,([\d.]+)h,[^,]*,(\S+)", out, re.M)
    if not found:
        raise SystemExit(f"cannot read the GPU quota, nothing pushed: {out}")
    if float(found[1]) < minimum:
        raise SystemExit(f"GPU quota too low: {found[1]} h left, need {minimum} h. Run this again after {found[2]}")
    return float(found[1])


def push(name, slot, owner, previous, settings=None):
    label = f"{name}-pilot" if settings and settings[1] else name
    kernel = f"{owner}/lrg-{label}-{slot}"
    meta = {
        "id": kernel, "title": f"lrg {label} {slot}", "code_file": f"{name}.ipynb", "language": "python",
        "kernel_type": "notebook", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "kernel_sources": [f"{owner}/lrg-{label}-{previous}"] if previous else [],
    }
    with tempfile.TemporaryDirectory() as tmp:
        book = json.loads((ROOT / "kaggle" / f"{name}.ipynb").read_text(encoding="utf-8"))
        if settings:
            (cell,) = [c for c in book["cells"] if c["source"].startswith(SETTINGS)]
            cell["source"] = SETTINGS + ", ".join(map(repr, settings))
        (Path(tmp) / f"{name}.ipynb").write_text(json.dumps(book, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (Path(tmp) / "kernel-metadata.json").write_text(json.dumps(meta), encoding="utf-8")
        out = must("kernels", "push", "-p", tmp, "--accelerator", "NvidiaTeslaT4")
    print(out.strip(), flush=True)
    if "successfully pushed" not in out or "not valid" in out:
        raise SystemExit(f"push failed or lost its input: {out}")
    version = re.search(r"version (\d+)", out)[1]
    return f"{kernel}/{version}"  # without it, the previous version's COMPLETE could be read


def run(name, pilot=False):
    protocol = protocol_commit() if name == "experiment" else None
    owner = re.search(r"username: (\S+)", must("config", "view"))[1]
    label = f"{name}-pilot" if pilot else name
    kernels = {slot: f"{owner}/lrg-{label}-{slot}" for slot in "ab"}
    folders = {slot: RUNS / label / slot for slot in "ab"}
    states = {slot: status(k) for slot, k in kernels.items()}
    progress = {s: fetch(kernels[s], folders[s]) for s, state in states.items() if state == "COMPLETE"}
    current = next((s for s, state in states.items() if state in ACTIVE), None)
    build_id = json.loads((ROOT / "kaggle" / f"{name}.ipynb").read_text(encoding="utf-8"))["metadata"]["lrg_build"]
    build_id += "-pilot" if pilot else ""  # as the notebook reports it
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
            quota = check_quota(MIN_QUOTA.get(name, DEFAULT_QUOTA))
            kernels[current] = push(name, current, owner, latest, protocol and (protocol, pilot, quota))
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
    name, *flags = sys.argv[1:] or [""]
    if not (ROOT / "kaggle" / f"{name}.ipynb").exists() or flags not in ([], ["--pilot"] * (name == "experiment")):
        raise SystemExit("usage: kaggle_run.py <notebook name>, for example phase0, or: kaggle_run.py experiment --pilot")
    run(name, pilot=bool(flags))
