"""Rollout state in SQLite: every pointer change is written in one transaction with its event."""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

from lrg.core.types import Row

Side = Literal["stable", "canary"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS rollout (
    id INTEGER PRIMARY KEY,
    stable_id TEXT NOT NULL,
    canary_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    look INTEGER NOT NULL DEFAULT 1 CHECK (look IN (1, 2, 3))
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
-- probes are our own questions, so they are kept whole; live requests never store content
CREATE TABLE IF NOT EXISTS probe (
    rollout_id INTEGER NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('stable', 'canary')),
    row_id TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (rollout_id, side, row_id)
);
CREATE TABLE IF NOT EXISTS request (
    rollout_id INTEGER,
    release_id TEXT NOT NULL,
    at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    status INTEGER NOT NULL,
    latency_ms REAL,
    tokens INTEGER,
    violation TEXT
);
CREATE INDEX IF NOT EXISTS request_by_rollout ON request (rollout_id);
-- INSERT OR REPLACE deletes without firing the delete trigger
CREATE TRIGGER IF NOT EXISTS event_no_replace BEFORE INSERT ON event
    WHEN EXISTS (SELECT 1 FROM event WHERE id = NEW.id)
    BEGIN SELECT RAISE(ABORT, 'event is append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON event
    BEGIN SELECT RAISE(ABORT, 'event is append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON event
    BEGIN SELECT RAISE(ABORT, 'event is append-only'); END;
"""


class RolloutActiveError(RuntimeError):
    pass


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.db = sqlite3.connect(path, isolation_level=None)  # transactions are explicit
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    @contextmanager
    def controller_lock(self) -> Iterator[None]:
        """Held while a controller runs. It is an OS file lock (through SQLite), so a crash releases it."""
        lock = sqlite3.connect(f"{self.path}.lock", timeout=0, isolation_level=None)
        try:
            try:
                lock.execute("BEGIN EXCLUSIVE")
            except sqlite3.OperationalError as e:
                raise ValueError(f"another controller is running on {self.path}") from e
            yield
        finally:
            lock.close()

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
        """The running rollout: id, stable_id, canary_id, look, weight (percent of traffic on the canary)."""
        row = self.db.execute(
            "SELECT r.id, r.stable_id, r.canary_id, r.look, p.weight FROM rollout r, pointer p "
            "WHERE r.status = 'active'"
        ).fetchone()
        return None if row is None else dict(row)

    def require_active(self, rollout_id: int) -> dict[str, Any]:
        rollout = self.active()
        if rollout is None or rollout["id"] != rollout_id:
            raise RuntimeError(f"rollout {rollout_id} is not the active one")
        return rollout

    def rollout(self, rollout_id: int | None = None) -> dict[str, Any] | None:
        """One rollout, finished or not (the newest when no id is given): id, stable_id, canary_id, status, look."""
        row = self.db.execute(
            "SELECT * FROM rollout WHERE id = COALESCE(?, (SELECT MAX(id) FROM rollout))", (rollout_id,)
        ).fetchone()
        return None if row is None else dict(row)

    def latest(self, stable_id: str, canary_id: str) -> dict[str, Any] | None:
        """The newest rollout of this pair of releases, finished or not."""
        row = self.db.execute(
            "SELECT * FROM rollout WHERE stable_id = ? AND canary_id = ? ORDER BY id DESC LIMIT 1",
            (stable_id, canary_id),
        ).fetchone()
        return None if row is None else dict(row)

    def pointer(self) -> tuple[str, str | None, int] | None:
        """(stable_id, canary_id, weight), also when no rollout is active; None before the first release."""
        row = self.db.execute("SELECT stable_id, canary_id, weight FROM pointer").fetchone()
        return None if row is None else tuple(row)

    def _require_stable(self, stable_id: str) -> None:
        current = self.pointer()
        if current and current[0] != stable_id:
            raise RuntimeError(f"the stable release is {current[0]}, not {stable_id}")

    def set_stable(self, stable_id: str) -> None:
        """Name the first stable release; later ones only come from a promoted rollout."""
        with self._transaction():
            self._require_stable(stable_id)
            if self.pointer() is None:
                self._point(stable_id, None, 0)
                self._event(None, "stable", {"stable_id": stable_id})

    def _point(self, stable_id: str, canary_id: str | None, weight: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO pointer VALUES (1, ?, ?, ?)", (stable_id, canary_id, weight))

    def _event(self, rollout_id: int | None, kind: str, data: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO event (rollout_id, kind, data) VALUES (?, ?, ?)",
            (rollout_id, kind, json.dumps(data, ensure_ascii=False)),
        )

    def start(self, stable_id: str, canary_id: str, inputs: str | None = None) -> int:
        """Open a rollout with no traffic on the canary yet. inputs: hash of what it will be judged with."""
        with self._transaction():
            if running := self.active():
                raise RolloutActiveError(
                    f"rollout {running['id']} of {running['canary_id']} is still active; finish or abort it first"
                )
            self._require_stable(stable_id)
            cursor = self.db.execute("INSERT INTO rollout (stable_id, canary_id) VALUES (?, ?)", (stable_id, canary_id))
            rollout_id = cursor.lastrowid
            assert rollout_id is not None
            self._point(stable_id, canary_id, 0)
            data = {"stable_id": stable_id, "canary_id": canary_id, "inputs": inputs}
            self._event(rollout_id, "start", data)
        return rollout_id

    def advance(self, rollout_id: int, weight: int, *, look: int | None = None, expect: int | None = None) -> None:
        """expect: the look the caller believes the rollout is at; refused when it has moved."""
        with self._transaction():
            r = self.require_active(rollout_id)
            if expect is not None and r["look"] != expect:
                raise RuntimeError(f"rollout {rollout_id} is at look {r['look']}, not {expect}")
            look = r["look"] if look is None else look
            self.db.execute("UPDATE rollout SET look = ? WHERE id = ?", (look, rollout_id))
            self._point(r["stable_id"], r["canary_id"], weight)
            self._event(rollout_id, "advance", {"weight": weight, "look": look})

    def finish(self, rollout_id: int, outcome: Literal["PROMOTE", "HOLD", "ROLLBACK"], reasons: Sequence[str]) -> None:
        """Close the rollout; only PROMOTE makes the canary the stable release."""
        with self._transaction():
            r = self.require_active(rollout_id)
            self.db.execute("UPDATE rollout SET status = ? WHERE id = ?", (outcome, r["id"]))
            self._point(r["canary_id"] if outcome == "PROMOTE" else r["stable_id"], None, 0)
            self._event(r["id"], "finish", {"outcome": outcome, "reasons": list(reasons)})

    def save_probe(self, rollout_id: int, side: Side, row: Row) -> None:
        """Keep one probe answer; asking a row again replaces it."""
        self.db.execute(
            "INSERT OR REPLACE INTO probe VALUES (?, ?, ?, ?)",
            (rollout_id, side, row.id, json.dumps(asdict(row), ensure_ascii=False)),
        )

    def probes(self, rollout_id: int, side: Side) -> dict[str, Row]:
        rows = self.db.execute("SELECT data FROM probe WHERE rollout_id = ? AND side = ?", (rollout_id, side))
        answers = (json.loads(data) for (data,) in rows)
        return {
            d["id"]: Row(**{**d, "tool_calls": tuple(d["tool_calls"]), "slices": tuple(d["slices"])}) for d in answers
        }

    def pause(self, rollout_id: int, drop: Sequence[str], data: dict[str, Any]) -> None:
        """In one piece: no traffic on the canary, forget both answers of the rows in `drop`, record why."""
        with self._transaction():
            r = self.require_active(rollout_id)
            self.db.executemany(
                "DELETE FROM probe WHERE rollout_id = ? AND row_id = ?", [(rollout_id, i) for i in drop]
            )
            self._point(r["stable_id"], r["canary_id"], 0)
            self._event(rollout_id, "advance", {"weight": 0, "look": r["look"]})
            self._event(rollout_id, "pause", data)

    def live(self, rollout_id: int, release_id: str, after: int = 0) -> list[tuple[int, bool]]:
        """(sequence number, failed: status other than 200) of one side's live requests after `after`, in order."""
        rows = self.db.execute(
            "SELECT rowid, status != 200 FROM request WHERE rollout_id = ? AND release_id = ? AND rowid > ? "
            "ORDER BY rowid",
            (rollout_id, release_id, after),
        )
        return [(seq, bool(failed)) for seq, failed in rows]

    def last_request(self) -> int:
        """Sequence number of the newest live request, 0 when there is none."""
        return self.db.execute("SELECT COALESCE(MAX(rowid), 0) FROM request").fetchone()[0]

    def log_request(
        self,
        rollout_id: int | None,
        release_id: str,
        *,
        status: int,
        latency_ms: float | None = None,
        tokens: int | None = None,
        violation: str | None = None,
    ) -> None:
        """One live request: metadata only. status is the HTTP status, 0 for no answer; violation is a code."""
        self.db.execute(
            "INSERT INTO request (rollout_id, release_id, status, latency_ms, tokens, violation) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (rollout_id, release_id, status, latency_ms, tokens, violation),
        )

    def request_counts(
        self, rollout_id: int, *, skip: Sequence[tuple[int, int]] = (), upto: int | None = None
    ) -> dict[str, tuple[int, int]]:
        """release_id -> (requests, bad ones: status other than 200, or a violation) since the rollout began.

        Left out: sequence numbers in (from, to] of each pair in `skip`, and everything after `upto`.
        """
        where, args = "rollout_id = ?", [rollout_id]
        if upto is not None:
            where, args = where + " AND rowid <= ?", [*args, upto]
        for start, end in skip:
            where, args = where + " AND NOT (rowid > ? AND rowid <= ?)", [*args, start, end]
        rows = self.db.execute(
            "SELECT release_id, COUNT(*), SUM(status != 200 OR violation IS NOT NULL) FROM request "
            f"WHERE {where} GROUP BY release_id",  # only fixed text is put into the statement
            args,
        )
        return {release: (n, bad) for release, n, bad in rows}

    def append_event(self, kind: str, data: dict[str, Any], rollout_id: int | None = None) -> None:
        """Without rollout_id the event goes to the active rollout, if there is one."""
        with self._transaction():
            if rollout_id is None and (rollout := self.active()):
                rollout_id = rollout["id"]
            self._event(rollout_id, kind, data)

    def events(self) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM event ORDER BY id").fetchall()
        return [{**dict(r), "data": json.loads(r["data"])} for r in rows]
