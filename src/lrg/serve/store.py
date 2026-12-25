"""Rollout state in SQLite: every pointer change is written in one transaction with its event."""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

SCHEMA = """
CREATE TABLE IF NOT EXISTS rollout (
    id INTEGER PRIMARY KEY,
    stable_id TEXT NOT NULL,
    canary_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_rollout ON rollout (status) WHERE status = 'active';
CREATE TABLE IF NOT EXISTS pointer (
    one INTEGER PRIMARY KEY CHECK (one = 1),
    stable_id TEXT NOT NULL,
    canary_id TEXT,
    weight INTEGER NOT NULL CHECK (weight BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY,
    rollout_id INTEGER,
    at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    kind TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON event
    BEGIN SELECT RAISE(ABORT, 'event is append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON event
    BEGIN SELECT RAISE(ABORT, 'event is append-only'); END;
"""


class RolloutActiveError(RuntimeError):
    pass


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, isolation_level=None)  # transactions are explicit
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE")  # take the write lock before reading the state
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.rollback()
            raise

    def active(self) -> dict[str, Any] | None:
        """The running rollout: id, stable_id, canary_id, weight (percent of traffic on the canary)."""
        row = self.db.execute(
            "SELECT r.id, r.stable_id, r.canary_id, p.weight FROM rollout r, pointer p WHERE r.status = 'active'"
        ).fetchone()
        return None if row is None else dict(row)

    def _require_active(self) -> dict[str, Any]:
        rollout = self.active()
        if rollout is None:
            raise RuntimeError("no active rollout")
        return rollout

    def _point(self, stable_id: str, canary_id: str | None, weight: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO pointer VALUES (1, ?, ?, ?)", (stable_id, canary_id, weight))

    def _event(self, rollout_id: int | None, kind: str, data: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO event (rollout_id, kind, data) VALUES (?, ?, ?)",
            (rollout_id, kind, json.dumps(data, ensure_ascii=False)),
        )

    def start(self, stable_id: str, canary_id: str) -> int:
        """Open a rollout with no traffic on the canary yet."""
        with self._transaction():
            if running := self.active():
                raise RolloutActiveError(
                    f"rollout {running['id']} of {running['canary_id']} is still active; finish or abort it first"
                )
            cursor = self.db.execute("INSERT INTO rollout (stable_id, canary_id) VALUES (?, ?)", (stable_id, canary_id))
            rollout_id = cursor.lastrowid
            assert rollout_id is not None
            self._point(stable_id, canary_id, 0)
            self._event(rollout_id, "start", {"stable_id": stable_id, "canary_id": canary_id})
        return rollout_id

    def advance(self, weight: int) -> None:
        with self._transaction():
            r = self._require_active()
            self._point(r["stable_id"], r["canary_id"], weight)
            self._event(r["id"], "advance", {"weight": weight})

    def finish(self, outcome: Literal["PROMOTE", "HOLD", "ROLLBACK"], reasons: Sequence[str]) -> None:
        """Close the rollout; only PROMOTE makes the canary the stable release."""
        with self._transaction():
            r = self._require_active()
            self.db.execute("UPDATE rollout SET status = ? WHERE id = ?", (outcome, r["id"]))
            self._point(r["canary_id"] if outcome == "PROMOTE" else r["stable_id"], None, 0)
            self._event(r["id"], "finish", {"outcome": outcome, "reasons": list(reasons)})

    def append_event(self, kind: str, data: dict[str, Any]) -> None:
        with self._transaction():
            rollout = self.active()
            self._event(None if rollout is None else rollout["id"], kind, data)

    def events(self) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM event ORDER BY id").fetchall()
        return [{**dict(r), "data": json.loads(r["data"])} for r in rows]
