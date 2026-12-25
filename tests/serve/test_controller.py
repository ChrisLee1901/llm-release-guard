import json
import sqlite3
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from llama import FakeLlama

from lrg import cli
from lrg.core.config import load_contract, load_release, release_id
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
    """Answers as the releases in `serves`, in turn; the last one stays."""
    serves = [S]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # type: ignore[override]
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("X-LRG-Release", serves.pop(0) if len(serves) > 1 else serves[0])
            self.send_header("Content-Length", "0")
            self.end_headers()

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", serves
    http.shutdown()
    http.server_close()


def make(store, fakes, **kw):
    return Controller(store, CONTRACT, (STABLE, fakes[0].url), (CANARY, fakes[1].url), PROBES, root=ROOT, **kw)


def test_each_release_takes_examples_from_its_own_file(store, fakes):
    own = replace(CANARY, prompt={**STABLE.prompt, "examples_file": "experiments/gate/examples/old-labels.jsonl"})
    c = Controller(store, CONTRACT, (STABLE, fakes[0].url), (own, fakes[1].url), PROBES, root=ROOT)
    for side in ("stable", "canary"):
        c._ask(side, ITEMS[0])
    stable, canary = (fake.bodies[-1]["messages"][1]["content"] for fake in fakes)
    assert "_" in stable and "_" not in canary  # alarm_set is alarm in the old labels


def opened(store, fakes):
    """An active rollout that has not been run yet."""
    make(store, fakes)._open()
    return store.active()["id"]


def down(fakes):
    for fake in fakes:
        fake.behaviour = {i["id"]: "500" for i in ITEMS}


def up(fakes):
    for fake in fakes:
        fake.behaviour = {}


def kill():
    raise KeyboardInterrupt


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
    with monkeypatch.context() as m:
        after_saves(m, 251, kill)  # mid look 2, the stable half of a pair
        with pytest.raises(KeyboardInterrupt):
            make(store, fakes).run()
    assert (store.active()["look"], store.active()["weight"]) == (2, 50)
    assert make(store, fakes).run() == "PROMOTE"
    assert sorted(fakes[0].calls) == sorted(fakes[1].calls) == sorted(i["id"] for i in ITEMS)
    assert weights(store) == [10, 50, 0, 50, 100]  # no traffic while the servers warm up again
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
    rollout = opened(store, fakes)
    for status in (0, 0, 0, 0, 0, 200):  # the run of five is not at the end
        store.log_request(rollout, C, status=status)
    assert make(store, fakes).run() == "ROLLBACK"
    assert events(store, "finish")[0]["reasons"] == ["canary_down"]
    assert fakes[1].calls == []


def test_live_violations_roll_back_at_the_end_of_a_look(store, fakes):
    rollout = opened(store, fakes)
    for n in range(60):
        store.log_request(rollout, S, status=200)
        store.log_request(rollout, C, status=200, violation="empty" if n % 2 else None)
    assert make(store, fakes).run() == "ROLLBACK"
    assert events(store, "finish")[0]["reasons"] == ["errors_up"]
    check = events(store, "live_check")[0]
    assert (check["stable"], check["canary"], check["skipped"]) == ([60, 0], [60, 30], False)


def test_last_look_compares_with_the_stable_traffic_of_earlier_looks(store, fakes, monkeypatch):
    rollout = opened(store, fakes)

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
    code, out = run_cli(capsys, "abort", "--db", str(path))
    assert code == 3 and "no gateway url" in out  # done, but nothing confirmed it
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
    monkeypatch.setattr(cli, "PROBE_ROWS", 100)
    release = "releases/massive-json/stable.toml"
    bad = "releases/massive-json/bad-half-labels.toml"
    args = ["start", "--db", str(tmp_path / "s.sqlite"), "--stable", release, "--canary", bad]
    args += ["--stable-url", fakes[0].url, "--canary-url", fakes[1].url]
    code, out = run_cli(capsys, *args)
    assert code == 1 and "ROLLBACK" in out and '"verified": false' in out
    code, out = run_cli(capsys, *args)  # the same command again must not put the bad release back
    assert code == 1 and "--new" in out
    assert run_cli(capsys, *args, "--new")[0] == 1


# C1
def test_a_finished_rollout_is_not_started_again(store, fakes):
    fakes[1].behaviour = {i["id"]: "500" for i in ITEMS}
    assert make(store, fakes).run() == "ROLLBACK"
    fakes[1].behaviour, calls = {}, len(fakes[1].calls)
    assert make(store, fakes).run() == "ROLLBACK"
    assert store.active() is None and len(fakes[1].calls) == calls and store.rollout()["id"] == 1
    assert len(events(store, "rollback_check")) == 1
    assert make(store, fakes).run(new=True) == "PROMOTE" and store.rollout()["id"] == 2
    assert make(store, fakes).run() == "PROMOTE" and store.rollout()["id"] == 2


def test_a_missing_rollback_check_is_made_on_restart(store, fakes, monkeypatch, gateway):
    fakes[1].behaviour = {i["id"]: "500" for i in ITEMS}
    with monkeypatch.context() as m:
        m.setattr(controller, "confirm_rollback", lambda *a: kill())
        with pytest.raises(KeyboardInterrupt):
            make(store, fakes, gateway_url=gateway[0]).run()
    assert make(store, fakes, gateway_url=gateway[0]).run() == "ROLLBACK"
    (check,) = events(store, "rollback_check")
    assert check["verified"] and 0 <= check["seconds"] < 120 and store.rollout()["id"] == 1


# I2
def test_pause_never_drops_rows_because_the_canary_failed(store, fakes):
    fakes[1].behaviour = {i["id"]: "500" for i in ITEMS[20:25]}
    fakes[0].behaviour = {ITEMS[0]["id"]: "500"}  # row 0 is also the health call, so stable looks unhealthy
    assert make(store, fakes, sleep=lambda s: up(fakes)).run() != "PAUSE"
    (paused,) = events(store, "pause")
    assert paused["dropped"] == [ITEMS[0]["id"]]
    assert all(store.probes(1, "canary")[i["id"]].error for i in ITEMS[20:25])


# I7
@pytest.mark.parametrize("change", ["contract", "probes"])
def test_resume_needs_the_same_contract_and_probes(store, fakes, change):
    opened(store, fakes)
    contract = replace(CONTRACT, margin=0.5) if change == "contract" else CONTRACT
    probes = [PROBES[0][1:], *PROBES[1:]] if change == "probes" else PROBES
    other = Controller(store, contract, (STABLE, fakes[0].url), (CANARY, fakes[1].url), probes, root=ROOT)
    with pytest.raises(ValueError, match="changed"):
        other.run()
    assert store.active()["weight"] == 0 and fakes[0].calls == []


# I8
def test_only_one_controller_per_store(store, path, fakes):
    other = Store(path)
    with other.controller_lock(), pytest.raises(ValueError, match="another controller"):
        make(store, fakes).run()
    other.close()
    assert store.rollout() is None
    assert make(store, fakes).run() == "PROMOTE"  # released


def test_advance_refuses_a_look_that_moved_on(store):
    store.set_stable(S)
    rollout = store.start(S, C)
    store.advance(rollout, 100, look=3)
    with pytest.raises(RuntimeError, match="look"):
        store.advance(rollout, 50, look=2, expect=1)
    assert (store.active()["look"], store.active()["weight"]) == (3, 100)


# I6
def test_an_unexpected_error_takes_the_traffic_off_the_canary(store, fakes, monkeypatch):
    def locked():
        raise sqlite3.OperationalError("database is locked")

    after_saves(monkeypatch, 250, locked)
    with pytest.raises(sqlite3.OperationalError):
        make(store, fakes).run()
    assert (store.active()["look"], store.active()["weight"]) == (2, 0)
    assert "locked" in events(store, "error")[0]["error"]


# I3
def test_failures_logged_during_the_pause_do_not_count(store, fakes, monkeypatch):
    down(fakes)

    def late(seconds):
        up(fakes)
        for _ in range(5):  # calls that were in flight when the pause began
            store.log_request(1, C, status=0)

    with monkeypatch.context() as m:
        after_saves(m, 100, kill)
        with pytest.raises(KeyboardInterrupt):
            make(store, fakes, sleep=late).run()
    assert make(store, fakes).run() == "PROMOTE"  # the restart honours the same cursor


# I4
def test_the_outage_is_left_out_of_the_live_counts(store, fakes, monkeypatch):
    rollout = opened(store, fakes)
    for _ in range(60):
        store.log_request(rollout, S, status=200)
        store.log_request(rollout, C, status=200)

    def outage():
        down(fakes)
        for _ in range(12):
            store.log_request(rollout, C, status=0)
            store.log_request(rollout, S, status=0)

    after_saves(monkeypatch, 450, outage)
    assert make(store, fakes, sleep=lambda s: up(fakes)).run() == "PROMOTE"
    check = events(store, "live_check")[-1]
    assert (check["stable"], check["canary"]) == ([60, 0], [60, 0])


# I5
def test_no_traffic_on_the_canary_until_both_servers_are_warm(store, fakes, monkeypatch):
    seen = []
    monkeypatch.setattr(controller, "warm_up", lambda url: seen.append(store.active()["weight"]))
    with monkeypatch.context() as m:
        after_saves(m, 250, kill)
        with pytest.raises(KeyboardInterrupt):
            make(store, fakes).run()
    assert make(store, fakes).run() == "PROMOTE"
    assert seen == [0, 0, 0, 0]


# I9
def test_hold_at_the_last_look_is_not_a_promotion(store, fakes):
    fakes[1].behaviour = {i["id"]: "wrong" for i in ITEMS[::50]}
    strict = replace(CONTRACT, margin=0.02)
    run = Controller(store, strict, (STABLE, fakes[0].url), (CANARY, fakes[1].url), PROBES, root=ROOT)
    assert run.run() == "HOLD" and store.pointer() == (S, None, 0)


def test_five_stable_failures_in_a_row_pause(store, fakes):
    fakes[0].behaviour = {i["id"]: "500" for i in ITEMS[120:125]}  # 2.5% at look 2: too few for the gate
    assert make(store, fakes, sleep=lambda s: up(fakes)).run() == "PROMOTE"
    assert len(events(store, "pause")) == 1


def test_scattered_canary_failures_are_not_a_dead_canary(store, fakes):
    fakes[1].behaviour = {i["id"]: "500" for i in ITEMS[10:100:20]}  # five, never two in a row
    rollout = opened(store, fakes)
    for _ in range(8):
        store.log_request(rollout, C, status=0)
        store.log_request(rollout, C, status=200)
    make(store, fakes).run()
    assert "canary_down" not in events(store, "finish")[0]["reasons"]
    assert sum(bool(r.error) for r in store.probes(1, "canary").values()) == 5


@pytest.mark.parametrize(("bad", "outcome"), [(6, "PROMOTE"), (9, "ROLLBACK")])
def test_live_alpha(store, fakes, bad, outcome):
    rollout = opened(store, fakes)  # p is 0.0137 for 6 of 60, 0.0013 for 9 of 60; the limit is 0.01/3
    for n in range(60):
        store.log_request(rollout, S, status=200)
        store.log_request(rollout, C, status=200, violation="empty" if n < bad else None)
    assert make(store, fakes).run() == outcome


def test_rows_dropped_from_an_earlier_look_are_asked_again(store, fakes):
    early = [ITEMS[10], ITEMS[30]]
    fakes[0].behaviour = {i["id"]: "500" for i in [*early, *ITEMS[120:125]]}
    assert make(store, fakes, sleep=lambda s: up(fakes)).run() == "PROMOTE"
    for item in early:
        assert fakes[0].calls.count(item["id"]) == fakes[1].calls.count(item["id"]) == 2


def test_the_same_release_twice_is_refused(store, fakes):
    with pytest.raises(ValueError, match="same release"):
        Controller(store, CONTRACT, (STABLE, fakes[0].url), (STABLE, fakes[1].url), PROBES, root=ROOT)


def test_a_partly_confirmed_rollback_is_not_verified(store, gateway):
    gateway[1][:] = [S, S, S, C, S]
    check = controller.confirm_rollback(store, 1, S, gateway[0], 0.0)
    assert check["releases"] == [S, S, S, C, S] and check["verified"] is False


# M1
def test_pauses_are_counted_across_restarts(store, fakes):
    down(fakes)
    slept = []

    def sleep(seconds):
        if seconds == 60:  # the shorter wait of a restart is let through
            slept.append(seconds)
            kill()

    for _ in range(5):
        with pytest.raises(KeyboardInterrupt):
            make(store, fakes, sleep=sleep).run()
    assert make(store, fakes, sleep=sleep).run() == "PAUSE" and len(slept) == 5
    assert [p["count"] for p in events(store, "pause")] == [1, 2, 3, 4, 5, 6]
    up(fakes)
    assert make(store, fakes, sleep=lambda s: None).run() == "PROMOTE"  # restarted once the servers were back


# M2
def test_a_pause_is_written_in_one_piece(store, fakes, monkeypatch):
    down(fakes)
    event = Store._event

    def die(self, rollout_id, kind, data):
        if kind == "pause":
            kill()
        event(self, rollout_id, kind, data)

    monkeypatch.setattr(Store, "_event", die)
    with pytest.raises(KeyboardInterrupt):
        make(store, fakes).run()
    assert store.active()["weight"] == 10 and len(store.probes(1, "stable")) == 5


# M3
@pytest.mark.parametrize("side", [0, 1])
def test_weight_is_not_restored_while_a_server_is_down(store, fakes, side):
    down(fakes)

    def repair_one(seconds):
        fakes[1 - side].behaviour = {}

    result = make(store, fakes, sleep=repair_one).run()
    assert weights(store).count(10) == 1
    assert result == ("PAUSE" if side == 0 else "ROLLBACK")  # a canary still dead after the pause is rolled back


# M5
def test_one_url_cannot_serve_two_models(store, fakes):
    other = replace(CANARY, server={**CANARY.server, "ctx": 2048})
    with pytest.raises(ValueError, match="URL"):
        Controller(store, CONTRACT, (STABLE, fakes[0].url), (other, fakes[0].url + "/"), PROBES, root=ROOT)
    Controller(store, CONTRACT, (STABLE, fakes[0].url), (CANARY, fakes[0].url), PROBES, root=ROOT)


# M6
@pytest.mark.parametrize("spoil", ["short", "duplicate"])
def test_cli_wants_the_full_probe_sets(tmp_path, capsys, monkeypatch, spoil):
    monkeypatch.chdir(ROOT)
    real = {n: load_split(f"probe{n}", ROOT) for n in (1, 2, 3)}
    real[3] = real[3][1:] if spoil == "short" else [real[1][0], *real[3][1:]]
    monkeypatch.setattr(cli, "load_split", lambda name: real[int(name[-1])])
    monkeypatch.setattr(cli, "Controller", lambda *a, **k: pytest.fail("started"))
    release = "releases/massive-json/stable.toml"
    args = ["start", "--db", str(tmp_path / "s.sqlite"), "--stable", release]
    args += ["--canary", "releases/massive-json/bad-half-labels.toml"]
    args += ["--stable-url", "http://127.0.0.1:1", "--canary-url", "http://127.0.0.1:2"]
    assert run_cli(capsys, *args)[0] == 3
    assert not (tmp_path / "s.sqlite").exists()


# N1
def test_an_outage_only_the_canary_had_stays_in_the_live_counts(store, fakes, monkeypatch):
    rollout = opened(store, fakes)
    for _ in range(60):
        store.log_request(rollout, S, status=200)
        store.log_request(rollout, C, status=200)
    save, saved = Store.save_probe, []

    def bursts(self, *args):
        save(self, *args)
        saved.append(1)
        if len(saved) in (10, 30, 50, 70, 90):
            for _ in range(5):
                store.log_request(rollout, C, status=0)
                store.log_request(rollout, S, status=200)
            fakes[0].behaviour = {ITEMS[0]["id"]: "500"}  # row 0 is answered; only the health call sees this

    monkeypatch.setattr(Store, "save_probe", bursts)
    assert make(store, fakes, sleep=lambda s: up(fakes)).run() == "ROLLBACK"
    assert [p["dropped"] for p in events(store, "pause")] == [[]] * 5
    assert events(store, "finish")[0]["reasons"] == ["errors_up"]


# N2
def test_an_old_promotion_that_no_longer_holds_is_not_reported(store, fakes):
    assert make(store, fakes).run() == "PROMOTE"
    store.finish(store.start(C, S), "PROMOTE", [])  # the old release came back
    with pytest.raises(ValueError, match="--new"):
        make(store, fakes).run()
    assert make(store, fakes).run(new=True) == "PROMOTE"


# N3
def test_a_restart_waits_out_the_pause(store, fakes):
    down(fakes)
    with pytest.raises(KeyboardInterrupt):
        make(store, fakes, sleep=lambda s: kill()).run()
    up(fakes)
    slept = []
    assert make(store, fakes, sleep=slept.append).run() == "PROMOTE"
    (rest,) = slept
    assert 0 < rest < 60
