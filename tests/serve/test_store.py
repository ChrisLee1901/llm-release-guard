import sqlite3

import pytest

from lrg.core.types import Row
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
    store.advance(1, 10)
    rollout = store.active()
    assert (rollout["stable_id"], rollout["canary_id"], rollout["weight"]) == ("s", "c", 10)
    store.append_event("look", {"look": 1})
    store.finish(1, "PROMOTE", ["not_worse"])
    assert store.active() is None
    assert kinds(store) == ["start", "advance", "look", "finish"]
    assert store.events()[-1]["data"] == {"outcome": "PROMOTE", "reasons": ["not_worse"]}
    assert store.pointer() == ("c", None, 0)


@pytest.mark.parametrize("outcome", ["HOLD", "ROLLBACK"])
def test_finish_without_promotion_keeps_stable(store, tmp_path, outcome):
    store.start("s", "c")
    store.advance(1, 50)
    store.finish(1, outcome, ["manual_abort"])
    assert store.pointer() == ("s", None, 0)
    store.start("s", "d")  # a finished rollout does not block the next one


def test_state_survives_a_restart(tmp_path):
    first = Store(tmp_path / "db")
    first.start("s", "c")
    first.advance(1, 50)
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
        store.advance(1, 10)
    with pytest.raises(RuntimeError):
        store.finish(1, "HOLD", [])
    assert store.events() == []


def test_pointer_and_event_are_one_transaction(store, tmp_path):
    other = sqlite3.connect(tmp_path / "store.sqlite", isolation_level=None)
    store.start("s", "c")
    store.advance(1, 10)
    other.execute("CREATE TRIGGER boom BEFORE INSERT ON event BEGIN SELECT RAISE(ABORT, 'boom'); END")
    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        store.advance(1, 50)
    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        store.finish(1, "PROMOTE", [])
    assert (rollout := store.active()) and (rollout["stable_id"], rollout["weight"]) == ("s", 10)
    assert kinds(store) == ["start", "advance"]


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE event SET kind = 'x'",
        "DELETE FROM event",
        "INSERT OR REPLACE INTO event (id, kind, data) VALUES (1, 'x', '{}')",
    ],
)
def test_events_are_append_only(store, tmp_path, sql):
    store.start("s", "c")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        sqlite3.connect(tmp_path / "store.sqlite").execute(sql)
    assert kinds(store) == ["start"]


def test_a_stale_controller_cannot_touch_the_next_rollout(tmp_path):
    a, b = Store(tmp_path / "db"), Store(tmp_path / "db")
    old = a.start("s", "bad")
    b.finish(old, "ROLLBACK", ["manual_abort"])
    b.start("s", "new")
    before = b.events()
    with pytest.raises(RuntimeError, match="not the active"):
        a.finish(old, "PROMOTE", [])
    with pytest.raises(RuntimeError, match="not the active"):
        a.advance(old, 100)
    assert b.pointer() == ("s", "new", 0)
    assert (rollout := b.active()) and rollout["weight"] == 0
    assert b.events() == before
    a.close()
    b.close()


def test_start_must_name_the_current_stable(store):
    store.finish(store.start("s", "c"), "PROMOTE", [])
    with pytest.raises(RuntimeError, match="stable"):
        store.start("s", "d")
    assert store.active() is None and store.pointer() == ("c", None, 0)


def test_initial_stable(store):
    assert store.pointer() is None
    store.set_stable("s")
    store.set_stable("s")  # a restart says the same thing again
    assert store.pointer() == ("s", None, 0)
    assert kinds(store) == ["stable"]
    with pytest.raises(RuntimeError, match="stable"):
        store.set_stable("other")
    with pytest.raises(RuntimeError, match="stable"):
        store.start("other", "c")
    store.start("s", "c")


def test_look_survives_weight_zero(tmp_path):
    first = Store(tmp_path / "db")
    rollout_id = first.start("s", "c")
    assert (rollout := first.active()) and rollout["look"] == 1
    first.advance(rollout_id, 50, look=2)
    first.advance(rollout_id, 0)
    first.close()
    second = Store(tmp_path / "db")
    assert (rollout := second.active()) and (rollout["look"], rollout["weight"]) == (2, 0)
    second.close()


def test_probe_answers_are_kept_per_rollout_and_side(tmp_path):
    first = Store(tmp_path / "db")
    rollout_id = first.start("s", "c")
    row = Row("1", "câu", "trả lời", {"intent": "x"}, ({"name": "f"},), latency_ms=1.5, slices=("a",))
    first.save_probe(rollout_id, "stable", row)
    first.save_probe(rollout_id, "canary", Row("1", "câu", "", error="timeout"))
    first.save_probe(rollout_id, "canary", Row("1", "câu", "lại"))  # asked again after an error
    first.close()
    second = Store(tmp_path / "db")
    assert second.probes(rollout_id, "stable") == {"1": row}
    assert second.probes(rollout_id, "canary") == {"1": Row("1", "câu", "lại")}
    assert second.probes(rollout_id + 1, "stable") == {}
    second.close()


def test_request_counts(store):
    rollout_id = store.start("s", "c")
    for release, status, violation in [
        ("s", 200, None),
        ("c", 200, None),
        ("c", 0, None),
        ("c", 500, None),
        ("c", 200, "bad_json"),
    ]:
        store.log_request(rollout_id, release, status=status, latency_ms=3.0, tokens=2, violation=violation)
    store.log_request(None, "s", status=500)  # traffic outside a rollout is not counted in it
    assert store.request_counts(rollout_id) == {"s": (1, 0), "c": (4, 3)}
