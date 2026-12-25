"""Checks of the Docker Compose stack, run by CI.

python3 scripts/demo.py ci          # fake profile: a good canary is promoted, a broken one rolled back
python scripts/demo.py smoke        # inside a container: both llama-servers answer 5 rows each
"""

import json
import os
import subprocess
import sys
import time
import urllib.request

COMPOSE = ["docker", "compose", "--profile", "fake"]
GATEWAY = "http://127.0.0.1:8080"
# canary release, the decision it must get, the controller's exit code for it
SCENARIOS = (
    ("releases/massive-json/good-reworded.toml", "PROMOTE", 0),
    ("releases/massive-json/bad-half-labels.toml", "ROLLBACK", 1),
)


def sh(args, env=None):
    """stdout of a command; its stderr goes straight to the log."""
    return subprocess.run(args, env=env, check=True, stdout=subprocess.PIPE, text=True, encoding="utf-8").stdout


def served_by(url=GATEWAY):
    """The release that answers through the published port."""
    body = json.dumps({"messages": [{"role": "user", "content": "đặt báo thức lúc bảy giờ sáng"}]}).encode()
    request = urllib.request.Request(url + "/v1/chat/completions", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.headers.get("X-LRG-Release")


def problem(want, code, got, status, served):
    """What is wrong with the end of a rollout, or None."""
    rollout, last = status.get("rollout") or {}, status.get("last_event") or {}
    if got != code or rollout.get("status") != want:
        return f"need {want} (exit {code}), got {rollout.get('status')} (exit {got})"
    if want == "ROLLBACK" and not (last.get("kind") == "rollback_check" and last["data"].get("verified")):
        return "the rollback was not confirmed through the gateway"
    stable = rollout["canary_id" if want == "PROMOTE" else "stable_id"]
    if served != stable:
        return f"the gateway answers with {served}, not {stable}"
    return None


def ci(sh=sh, served_by=served_by):
    failed = []
    for canary, want, code in SCENARIOS:
        env = {**os.environ, "CANARY_RELEASE": canary}
        start = time.monotonic()
        sh([*COMPOSE, "down", "-v"], env)
        try:
            sh([*COMPOSE, "up", "-d", "--build"], env)
            controller = sh([*COMPOSE, "ps", "-a", "-q", "controller"], env).strip()
            got = int(sh(["docker", "wait", controller], env))
            status = json.loads(
                sh([*COMPOSE, "exec", "-T", "gateway", "lrg", "canary", "status", "--db", "/state/lrg.db"], env)
            )
            wrong = problem(want, code, got, status, served_by())
            print(f"{canary}: {wrong or want} ({time.monotonic() - start:.0f} s, traffic mô phỏng)", flush=True)
            if wrong:
                failed.append(canary)
        finally:
            print(sh([*COMPOSE, "logs", "--no-color", "--tail", "40"], env), flush=True)
            sh([*COMPOSE, "down", "-v"], env)
    return 1 if failed else 0


def smoke(rows=5, wait=600):
    """Only proves that Compose loads a real model: no number is taken from here."""
    from pathlib import Path

    from lrg.core.config import load_release
    from lrg.run.client import WARM_UP, chat
    from lrg.run.prompt import Examples, build_request
    from lrg.run.runner import load_split

    examples = Examples(load_split("examples"))
    items = load_split("smoke")[:rows]
    failed = 0
    for side in ("STABLE", "CANARY"):
        url, release = os.environ[f"{side}_URL"], load_release(Path(os.environ[f"{side}_RELEASE"]))
        deadline = time.monotonic() + wait
        while True:
            try:
                urllib.request.urlopen(url + "/health", timeout=5).close()
                break
            except OSError:  # not listening yet, or still loading the model
                if time.monotonic() > deadline:
                    raise
                time.sleep(2)
        for item in items:
            reply = chat(url, build_request(release, item, examples), WARM_UP)
            failed += "error" in reply
            print(f"{side.lower()} {item['id']}: {reply.get('error') or 'answered'}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    command = {"ci": ci, "smoke": smoke}.get(sys.argv[1] if len(sys.argv) == 2 else "")
    if command is None:
        sys.exit("usage: demo.py ci|smoke")
    sys.exit(command())
