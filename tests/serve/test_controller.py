import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from llama import FakeLlama

from lrg import cli
from lrg.core.config import load_contract, load_release, release_id
from lrg.run.prompt import Examples
from lrg.run.runner import load_split
from lrg.serve import controller
from lrg.serve.controller import Controller, abort
from lrg.serve.store import Store

ROOT = Path(__file__).parents[2]
CONTRACT = load_contract(ROOT / "contracts/massive-json.toml")
STABLE = load_release(ROOT / "releases/massive-json/stable.toml")
CANARY = replace(STABLE, sampling={**STABLE.sampling, "max_tokens": 200})
S, C = release_id(STABLE, ROOT), release_id(CANARY, ROOT)
PROBES = [load_split(f"probe{look}", ROOT)[:100] for look in (1, 2, 3)]
ITEMS = [i for probe in PROBES for i in probe]


@pytest.fixture(scope="module")
def index():
    return Examples(load_split("examples", ROOT))


@pytest.fixture(autouse=True)
def one_index(monkeypatch, index):
    monkeypatch.setattr(controller, "Examples", lambda rows: index)  # building it takes seconds


@pytest.fixture
def path(tmp_path):
    return tmp_path / "store.sqlite"


@pytest.fixture
def store(path):
    s = Store(path)
    yield s
    s.close()


@pytest.fixture
def fakes():
    with FakeLlama(ITEMS) as stable, FakeLlama(ITEMS) as canary:
        yield stable, canary


@pytest.fixture
def gateway():
    """Answers every request as the release in `serves`."""
    serves = [S]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # type: ignore[override]
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("X-LRG-Release", serves[0])
            self.send_header("Content-Length", "0")
            self.end_headers()

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", serves
    http.shutdown()
    http.server_close()


def make(store, fakes, **kw):
    return Controller(store, CONTRACT, (STABLE, fakes[0].url), (CANARY, fakes[1].url), PROBES, root=ROOT, **kw)


def events(store, kind):
    return [e["data"] for e in store.events() if e["kind"] == kind]


def weights(store):
    return [d["weight"] for d in events(store, "advance")]


def after_saves(monkeypatch, count, action):
    """Run `action` right after the count-th probe answer is saved."""
    save, saved = Store.save_probe, []

    def hook(self, *args):
        save(self, *args)
        saved.append(1)
        if len(saved) == count:
            action()

    monkeypatch.setattr(Store, "save_probe", hook)


def test_three_looks_then_promote(store, fakes):
    order = []
    for side, fake in zip(("s", "c"), fakes, strict=True):
        fake.damage = lambda item, body, side=side: order.append(side) is not None
    assert make(store, fakes).run() == "PROMOTE"
    assert order == ["s", "c"] * 300
    assert weights(store) == [10, 50, 100]
    assert [d["decision"] for d in events(store, "look")] == [None, None, "PROMOTE"]
    assert all(d["skipped"] for d in events(store, "live_check"))
    assert store.pointer() == (C, None, 0)


def test_restart_continues_the_same_look(store, fakes, monkeypatch):
    def kill():
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        after_saves(m, 251, kill)  # mid look 2, the stable half of a pair
        with pytest.raises(KeyboardInterrupt):
            make(store, fakes).run()
    assert (store.active()["look"], store.active()["weight"]) == (2, 50)
    assert make(store, fakes).run() == "PROMOTE"
    assert sorted(fakes[0].calls) == sorted(fakes[1].calls) == sorted(i["id"] for i in ITEMS)
    assert weights(store) == [10, 50, 100]
    assert [d["look"] for d in events(store, "look")] == [1, 2, 3]


def test_abort_from_another_process_stops_the_controller(store, path, fakes, monkeypatch, gateway):
    def from_outside():
        other = Store(path)
        abort(other, gateway_url=gateway[0])
        other.close()

    after_saves(monkeypatch, 20, from_outside)
    assert make(store, fakes).run() == "ROLLBACK"
    assert len(fakes[0].calls) + len(fakes[1].calls) == 20
    assert store.active() is None and store.pointer() == (S, None, 0)
    assert events(store, "finish") == [{"outcome": "ROLLBACK", "reasons": ["manual_abort"]}]
    (check,) = events(store, "rollback_check")
    assert check["verified"] and check["releases"] == [S] * 5 and check["seconds"] >= 0


def test_abort_without_a_rollout(store):
    with pytest.raises(ValueError, match="no rollout"):
        abort(store)


@pytest.mark.parametrize("broken", ["score_pairs", "decide_look", "unpaired_worse"])
def test_a_broken_evaluator_holds(store, fakes, monkeypatch, broken):
    def boom(*args, **kwargs):
        raise KeyError("boom")

    monkeypatch.setattr(controller, broken, boom)
    monkeypatch.setattr(controller, "MIN_LIVE", 0)  # so that the live test is reached
    assert make(store, fakes).run() == "HOLD"
    assert store.pointer() == (S, None, 0)
    assert events(store, "finish") == [{"outcome": "HOLD", "reasons": ["evaluator_error"]}]


def test_dead_canary_is_rolled_back_at_once(store, fakes, gateway):
    fakes[1].behaviour = {i["id"]: "500" for i in ITEMS}
    assert make(store, fakes, gateway_url=gateway[0]).run() == "ROLLBACK"
    assert len(fakes[1].calls) == 5
    assert events(store, "finish")[0]["reasons"] == ["canary_down"]
    assert store.probes(1, "canary")[ITEMS[0]["id"]].error
    assert events(store, "rollback_check")[0]["verified"]


@pytest.mark.parametrize("serves", [C, None])
def test_an_unconfirmed_rollback_is_recorded(store, fakes, gateway, serves):
    fakes[1].behaviour = {i["id"]: "500" for i in ITEMS}
    gateway[1][0] = serves
    url = gateway[0] if serves else None
    assert make(store, fakes, gateway_url=url).run() == "ROLLBACK"
    assert events(store, "rollback_check")[0]["verified"] is False


def test_both_down_pauses_then_waits_for_a_human(store, fakes):
    for fake in fakes:
        fake.behaviour = {i["id"]: "500" for i in ITEMS}
    slept = []
    assert make(store, fakes, sleep=slept.append).run() == "PAUSE"
    assert slept == [60] * 5
    assert (store.active()["weight"], store.active()["look"]) == (0, 1)


def test_pause_then_recovery_asks_the_failed_rows_again(store, fakes):
    for fake in fakes:
        fake.behaviour = {i["id"]: "500" for i in ITEMS}

    def repair(seconds):
        assert store.active()["weight"] == 0
        for fake in fakes:
            fake.behaviour = {}

    assert make(store, fakes, sleep=repair).run() == "PROMOTE"
    assert not any(r.error for side in ("stable", "canary") for r in store.probes(1, side).values())


def test_stable_errors_found_by_the_gate_pause(store, fakes):
    fakes[0].behaviour = {i["id"]: "500" for i in PROBES[0][::10]}  # 10%, never 5 in a row
    slept = []
    assert make(store, fakes, sleep=slept.append).run() == "PAUSE"
    assert len(slept) == 5


def test_live_failures_in_a_row_roll_back(store, fakes):
    store.set_stable(S)
    rollout = store.start(S, C)
    for status in (0, 0, 0, 0, 0, 200):  # the run of five is not at the end
        store.log_request(rollout, C, status=status)
    assert make(store, fakes).run() == "ROLLBACK"
    assert events(store, "finish")[0]["reasons"] == ["canary_down"]
    assert fakes[1].calls == []


def test_live_violations_roll_back_at_the_end_of_a_look(store, fakes):
    store.set_stable(S)
    rollout = store.start(S, C)
    for n in range(60):
        store.log_request(rollout, S, status=200)
        store.log_request(rollout, C, status=200, violation="empty" if n % 2 else None)
    assert make(store, fakes).run() == "ROLLBACK"
    assert events(store, "finish")[0]["reasons"] == ["errors_up"]
    assert events(store, "live_check")[0] == {"look": 1, "stable": [60, 0], "canary": [60, 30], "skipped": False}


def test_last_look_compares_with_the_stable_traffic_of_earlier_looks(store, fakes, monkeypatch):
    store.set_stable(S)
    rollout = store.start(S, C)

    def traffic():
        for _ in range(60):
            store.log_request(rollout, S, status=500)  # only fallbacks reach stable at 100%

    for _ in range(60):
        store.log_request(rollout, S, status=200)
    after_saves(monkeypatch, 450, traffic)
    assert make(store, fakes).run() == "PROMOTE"
    assert events(store, "live_check")[-1]["stable"] == [60, 0]


def test_another_active_rollout_is_refused(store, fakes):
    store.set_stable(S)
    store.start(S, "other")
    with pytest.raises(ValueError, match="still active"):
        make(store, fakes).run()


def run_cli(capsys, *argv):
    with pytest.raises(SystemExit) as stop:
        cli.main(["canary", *argv])
    return stop.value.code, capsys.readouterr().out


def test_cli_status_and_abort(store, path, capsys):
    store.set_stable(S)
    rollout = store.start(S, C)
    store.advance(rollout, 10)
    code, out = run_cli(capsys, "status", "--db", str(path))
    status = json.loads(out)
    assert code == 0 and status["weight"] == 10 and status["rollout"]["status"] == "active"
    assert run_cli(capsys, "abort", "--db", str(path))[0] == 0
    assert store.pointer() == (S, None, 0)
    assert json.loads(run_cli(capsys, "status", "--db", str(path))[1])["rollout"]["status"] == "ROLLBACK"
    assert run_cli(capsys, "abort", "--db", str(path))[0] == 3


@pytest.mark.parametrize("command", ["status", "abort"])
def test_cli_needs_an_existing_store(tmp_path, capsys, command):
    assert run_cli(capsys, command, "--db", str(tmp_path / "no.sqlite"))[0] == 3
    assert not (tmp_path / "no.sqlite").exists()


def test_cli_start(tmp_path, fakes, capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(cli, "load_split", lambda name: PROBES[int(name[-1]) - 1])
    release = "releases/massive-json/stable.toml"
    bad = "releases/massive-json/bad-half-labels.toml"
    args = ["start", "--db", str(tmp_path / "s.sqlite"), "--stable", release, "--canary", bad]
    args += ["--stable-url", fakes[0].url, "--canary-url", fakes[1].url]
    code, out = run_cli(capsys, *args)
    assert code == 1 and "ROLLBACK" in out
