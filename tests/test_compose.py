"""The Compose stack, checked as far as it can be without Docker."""

import hashlib
import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import demo
import fetch_model
import pytest
import traffic
import yaml
from llama import FakeLlama

from lrg.cli import main
from lrg.core.config import load_release, release_id
from lrg.run.runner import load_split
from lrg.serve.store import Store

ROOT = Path(__file__).parents[1]
COMPOSE = yaml.safe_load((ROOT / "compose.yml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]
PINNED = r"\S+@sha256:[0-9a-f]{64}"
PORTS = {"gateway": "8080", "prometheus": "9090", "grafana": "3000"}  # this machine only


@pytest.mark.parametrize("name", SERVICES)
def test_every_service_is_pinned_unprivileged_and_limited(name):
    service = SERVICES[name]
    if service["image"] != "llm-release-guard:local":
        assert re.fullmatch(PINNED, service["image"])
        assert service["user"] not in ("root", "0")  # our own image sets USER itself
    assert service["mem_limit"] and service["cap_drop"] == ["ALL"]
    assert "healthcheck" in service or name == "models"  # the download runs once and exits
    assert service.get("ports", []) == ([f"127.0.0.1:{PORTS[name]}:{PORTS[name]}"] if name in PORTS else [])


def test_the_image():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert all(re.fullmatch(PINNED, line.split()[1]) for line in text.splitlines() if line.startswith("FROM "))
    assert re.findall(r"^USER (\S+)", text, re.M) == ["10001"]
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split("\n")
    assert [line for line in ignore if line and not line.startswith("#")][0] == "*"
    assert not any("wikilingua" in line or "truth" in line or line.endswith("splits") for line in ignore[1:])


def test_a_finished_rollout_is_never_redeployed_by_a_restart():
    assert SERVICES["controller"]["restart"] == "no"


def test_profiles():
    def on(profile):
        return {n for n, s in SERVICES.items() if profile in s.get("profiles", [profile])}

    assert on("real") == {"models", "llama-stable", "llama-canary", "gateway", "controller", "traffic"}
    assert on("gpu") == {"gateway", "controller", "traffic"}
    assert on("fake") == {"fake-stable", "fake-canary", "gateway", "controller", "fake-traffic"}
    assert on("obs") == {"gateway", "controller", "prometheus", "grafana"}
    assert SERVICES["traffic"]["command"][-1] == "${RATE:-0.1}"
    assert SERVICES["fake-traffic"]["command"][-1] == "${RATE:-2}"


def test_monitoring():
    prometheus, grafana = SERVICES["prometheus"], SERVICES["grafana"]
    assert prometheus["mem_limit"] == grafana["mem_limit"] == "512m"
    assert "--storage.tsdb.retention.time=3d" in prometheus["command"]
    # Grafana falls back to admin/admin when the variable is empty, so the container must not start then
    assert grafana["environment"]["GF_SECURITY_ADMIN_PASSWORD"] == "${GRAFANA_PASSWORD:-}"
    guard = grafana["entrypoint"][-1]
    assert 'test -n "$$GF_SECURITY_ADMIN_PASSWORD"' in guard and "!= admin" in guard and "exec /run.sh" in guard


def test_env_example_names_only_what_compose_reads():
    used = set(re.findall(r"\$\{(\w+)", (ROOT / "compose.yml").read_text(encoding="utf-8")))
    example = set(re.findall(r"^# (\w+)=", (ROOT / ".env.example").read_text(encoding="utf-8"), re.M))
    assert example == used


def test_the_real_model_job_never_blocks_a_pull_request():
    workflow = yaml.safe_load((ROOT / ".github/workflows/compose-real.yml").read_text(encoding="utf-8"))
    assert list(workflow[True]) == ["workflow_dispatch"]


def test_compose_arguments_follow_the_release(tmp_path):
    release = (ROOT / "releases/massive-json/bad-wrong-template.toml").read_text(encoding="utf-8")
    release = re.sub(r'sha256 = "\w+"', f'sha256 = "{hashlib.sha256(b"model").hexdigest()}"', release)
    (tmp_path / "r.toml").write_text(release, encoding="utf-8")
    (tmp_path / "Qwen3.5-0.8B-Q8_0.gguf").write_bytes(b"model")  # already there: nothing is downloaded
    fetch_model.for_compose(tmp_path, tmp_path / "r.toml", tmp_path / "r.toml")
    args = (tmp_path / "canary.args").read_bytes().decode().split("\0")[:-1]
    assert args[args.index("--host") + 1] == "0.0.0.0" and args[args.index("--port") + 1] == "8080"
    assert args[args.index("-c") + 1] == "4096" and "--metrics" in args
    assert args[args.index("--chat-template") + 1] == load_release(tmp_path / "r.toml").server["chat_template"]


def test_traffic_keeps_its_rate_and_counts_failures(capsys):
    waits = []
    with FakeLlama(load_split("smoke", ROOT), {}) as fake:
        sent, failed = traffic.send(fake.url, ["a"], 2, total=60, sleep=waits.append, clock=lambda: 0.0)
    assert (sent, failed) == (60, 0) and waits == [0.5] * 60
    assert "mô phỏng" in capsys.readouterr().out
    assert traffic.send("http://127.0.0.1:1", ["a"], 1, total=1, sleep=waits.append) == (1, 1)


def test_traffic_refuses_a_rate_of_zero():
    with pytest.raises(SystemExit):
        traffic.main(["--rate", "0"])


def status(outcome, verified=True):
    last = {"kind": "rollback_check", "data": {"verified": verified}} if outcome == "ROLLBACK" else {"kind": "finish"}
    return {"rollout": {"status": outcome, "stable_id": "old", "canary_id": "new"}, "last_event": last}


def test_what_the_ci_run_accepts():
    assert demo.problem("PROMOTE", 0, 0, status("PROMOTE"), "new") is None
    assert demo.problem("ROLLBACK", 1, 1, status("ROLLBACK"), "old") is None
    assert demo.problem("PROMOTE", 0, 2, status("HOLD"), "old")
    assert demo.problem("ROLLBACK", 1, 3, status("ROLLBACK"), "old")
    assert demo.problem("ROLLBACK", 1, 1, status("ROLLBACK", verified=False), "old")
    assert demo.problem("ROLLBACK", 1, 1, status("ROLLBACK"), "new")


@pytest.mark.parametrize("decisions, code", [(("PROMOTE", "ROLLBACK"), 0), (("PROMOTE", "PROMOTE"), 1)])
def test_the_ci_run_fails_on_a_wrong_decision_and_cleans_up(decisions, code):
    calls, results = [], iter(decisions)
    now = {}

    def sh(args, env=None):
        calls.append(args)
        if args[1] == "wait":
            now["outcome"] = next(results)
            return "0\n" if now["outcome"] == "PROMOTE" else "1\n"
        return json.dumps(status(now["outcome"])) if "status" in args else "id\n"

    assert demo.ci(sh, lambda: "new" if now["outcome"] == "PROMOTE" else "old") == code
    assert calls[-1][-2:] == ["down", "-v"]


def test_smoke_asks_both_servers(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    with FakeLlama(load_split("smoke", ROOT)) as fake:
        for side in ("STABLE", "CANARY"):
            monkeypatch.setenv(f"{side}_URL", fake.url)
            monkeypatch.setenv(f"{side}_RELEASE", "releases/ci/stable.toml")
        assert demo.smoke() == 0
    assert len(fake.calls) == 10


def test_the_gateway_command_serves_the_stable_release(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    stable, canary = (f"releases/massive-json/{n}.toml" for n in ("stable", "bad-half-labels"))
    with FakeLlama(load_split("smoke", ROOT)) as fake:
        args = ["gateway", "--db", str(tmp_path / "db"), "--port", str(port)]
        args += ["--stable", stable, "--canary", canary, "--stable-url", fake.url, "--canary-url", fake.url]
        process = subprocess.Popen([sys.executable, "-c", "from lrg.cli import main; main()", *args], cwd=ROOT)
        try:
            deadline = time.monotonic() + 60
            while True:
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2).close()
                    break
                except OSError:
                    assert process.poll() is None and time.monotonic() < deadline
                    time.sleep(0.2)
            assert demo.served_by(f"http://127.0.0.1:{port}") == release_id(load_release(ROOT / stable), ROOT)
        finally:
            process.kill()
            process.wait()


def test_the_gateway_command_refuses_a_database_that_serves_something_else(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    store = Store(tmp_path / "db")
    store.set_stable("000000000000")
    store.close()
    release = "releases/massive-json/stable.toml"
    args = ["gateway", "--db", str(tmp_path / "db"), "--stable", release, "--canary", release]
    with pytest.raises(SystemExit) as e:
        main([*args, "--stable-url", "http://a", "--canary-url", "http://b"])
    assert e.value.code == 3 and "000000000000" in capsys.readouterr().err
