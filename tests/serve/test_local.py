import socket
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest

from lrg.core.config import load_contract, load_release, release_id
from lrg.run.prompt import Examples
from lrg.run.runner import load_split
from lrg.run.server import ServerDied
from lrg.serve import controller, gateway, local
from lrg.serve.store import Store

ROOT = Path(__file__).parents[2]
FAKE = [sys.executable, str(ROOT / "tests/fakes/llama.py")]
CONTRACT = load_contract(ROOT / "contracts/massive-json.toml")
STABLE = load_release(ROOT / "releases/massive-json/stable.toml")
RERUN = replace(STABLE, name="stable-rerun")
BAD = load_release(ROOT / "releases/massive-json/bad-half-labels.toml")
PROBES = [load_split(f"probe{look}", ROOT)[:100] for look in (1, 2, 3)]
INPUTS = [i["input"] for i in load_split("smoke", ROOT)]


@pytest.fixture(scope="module")
def index():
    return Examples(load_split("examples", ROOT))


def closed(port):
    # the venv python.exe on Windows is a launcher: the server under it dies a moment after the launcher
    for _ in range(50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return True
        time.sleep(0.1)
    return False


@pytest.fixture
def play(tmp_path, monkeypatch, index):
    monkeypatch.setattr("lrg.run.server.verified", lambda model, path: path)
    for module in (controller, gateway):
        monkeypatch.setattr(module, "Examples", lambda rows: index)  # building it takes seconds
    (tmp_path / STABLE.model["file"]).write_bytes(b"")
    servers, threads = [], threading.active_count()

    def go(canary, command=FAKE):
        return local.run(
            CONTRACT,
            STABLE,
            canary,
            PROBES,
            tmp_path / "store.sqlite",
            inputs=INPUTS,
            root=ROOT,
            command=command,
            models=tmp_path,
            on_server=servers.append,
        )

    yield go, servers, tmp_path / "store.sqlite"
    assert servers and all(s.process.poll() is not None for s in servers)
    assert threading.active_count() == threads  # the gateway and the traffic are gone
    for port in (8081, 8082):
        assert closed(port)


def read(db):
    store = Store(db)
    try:
        checks = [e["data"] for e in store.events() if e["kind"] == "rollback_check"]
        return store.pointer(), checks, store.request_counts(1)
    finally:
        store.close()


def test_a_good_release_is_promoted(play):
    go, _, db = play
    result = go(RERUN)
    pointer, checks, live = read(db)
    assert result["decision"] == "PROMOTE" and pointer == (release_id(RERUN, ROOT), None, 0) and not checks
    assert result["traffic"]["sent"] >= sum(n for n, _ in live.values()) > 0
    assert result["traffic"]["failed"] == 0


def test_a_bad_release_is_rolled_back(play):
    go, _, db = play
    result = go(BAD)
    pointer, checks, _ = read(db)
    assert result["decision"] == "ROLLBACK" and pointer == (release_id(STABLE, ROOT), None, 0)
    assert checks[0]["verified"] and checks[0]["seconds"] >= 0, checks


def test_a_server_that_does_not_start_stops_the_other(play, monkeypatch):
    go, servers, _ = play
    real = local.Server

    def server(release, *args, command, **kw):
        if release.name == BAD.name:
            command = [sys.executable, "-c", "raise SystemExit(3)"]
        return real(release, *args, command=command, **kw)

    monkeypatch.setattr(local, "Server", server)
    with pytest.raises(ServerDied):
        go(BAD)
    assert len(servers) == 2


def test_a_failing_controller_leaves_nothing_running(play, monkeypatch):
    go, _, _ = play

    def fail(self, **kw):
        raise KeyError("boom")

    monkeypatch.setattr(controller.Controller, "run", fail)
    with pytest.raises(KeyError):
        go(RERUN)
