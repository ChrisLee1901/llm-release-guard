import sqlite3

import pytest

from lrg.serve.store import RolloutActiveError, Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "store.sqlite")
    yield s
    s.close()


def kinds(store):
    return [e["kind"] for e in store.events()]


def test_lifecycle(store, tmp_path):
    assert store.active() is None
    store.start("s", "c")
    store.advance(10)
    rollout = store.active()
    assert (rollout["stable_id"], rollout["canary_id"], rollout["weight"]) == ("s", "c", 10)
    store.append_event("look", {"look": 1})
    store.finish("PROMOTE", ["not_worse"])
    assert store.active() is None
    assert kinds(store) == ["start", "advance", "look", "finish"]
    assert store.events()[-1]["data"] == {"outcome": "PROMOTE", "reasons": ["not_worse"]}
    pointer = sqlite3.connect(tmp_path / "store.sqlite").execute("SELECT stable_id, canary_id, weight FROM pointer")
    assert pointer.fetchall() == [("c", None, 0)]


@pytest.mark.parametrize("outcome", ["HOLD", "ROLLBACK"])
def test_finish_without_promotion_keeps_stable(store, tmp_path, outcome):
    store.start("s", "c")
    store.advance(50)
    store.finish(outcome, ["manual_abort"])
    pointer = sqlite3.connect(tmp_path / "store.sqlite").execute("SELECT stable_id, canary_id, weight FROM pointer")
    assert pointer.fetchall() == [("s", None, 0)]
    store.start("s", "d")  # a finished rollout does not block the next one


def test_state_survives_a_restart(tmp_path):
    first = Store(tmp_path / "db")
    first.start("s", "c")
    first.advance(50)
    first.close()
    second = Store(tmp_path / "db")
    assert (rollout := second.active()) and rollout["weight"] == 50
    assert kinds(second) == ["start", "advance"]
    second.close()


def test_one_active_rollout(store):
    store.start("s", "c")
    with pytest.raises(RolloutActiveError, match="c"):
        store.start("s", "d")
    assert (rollout := store.active()) and rollout["canary_id"] == "c"
    assert kinds(store) == ["start"]


def test_changes_need_an_active_rollout(store):
    with pytest.raises(RuntimeError):
        store.advance(10)
    with pytest.raises(RuntimeError):
        store.finish("HOLD", [])
    assert store.events() == []


def test_pointer_and_event_are_one_transaction(store, tmp_path):
    other = sqlite3.connect(tmp_path / "store.sqlite", isolation_level=None)
    store.start("s", "c")
    store.advance(10)
    other.execute("CREATE TRIGGER boom BEFORE INSERT ON event BEGIN SELECT RAISE(ABORT, 'boom'); END")
    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        store.advance(50)
    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        store.finish("PROMOTE", [])
    assert (rollout := store.active()) and (rollout["stable_id"], rollout["weight"]) == ("s", 10)
    assert kinds(store) == ["start", "advance"]


@pytest.mark.parametrize("sql", ["UPDATE event SET kind = 'x'", "DELETE FROM event"])
def test_events_are_append_only(store, tmp_path, sql):
    store.start("s", "c")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        sqlite3.connect(tmp_path / "store.sqlite").execute(sql)
    assert kinds(store) == ["start"]
