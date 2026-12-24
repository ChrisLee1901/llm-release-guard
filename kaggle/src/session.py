"""Stop at 11:20/11:30, save everything, resume in the next Kaggle session (stdlib only)."""

import hashlib
import json
import shutil
import subprocess
import threading
import time
import traceback
import zipfile
from pathlib import Path

STOP = 11 * 3600 + 20 * 60  # no new call from here
PACK = 11 * 3600 + 28 * 60  # the watchdog closes even if a call hangs; leaves 2 minutes to pack
END = 11 * 3600 + 30 * 60


class Stop(Exception):
    """Out of time: unwind the worker, keep the results."""


def session_age():
    """Seconds since the Kaggle session (process 1) started; 5 minutes when unreadable."""
    try:
        out = subprocess.run(["ps", "-o", "etimes=", "-p", "1"], capture_output=True, text=True, check=True)
        return float(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 300.0


def parse(raw):
    """Valid rows of a JSONL file; drops a line cut in half."""
    rows = []
    for line in raw.split(b"\n")[:-1]:  # text after the last newline was never fully written
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and "id" in row:
            rows.append(row)
    return rows


class Session:
    def __init__(self, work: Path, previous: Path | None, *, clock=time.monotonic, elapsed0: float, build=""):
        self.work, self.out, self.logs = work, work / "out", work / "logs"
        self.clock, self.offset = clock, elapsed0 - clock()
        self.build = build
        self.lock = threading.RLock()
        self.closed = self.returned = False
        self.error = None
        self.warnings, self.servers = [], []
        self.jobs = {}  # job_id -> planned ids, in order
        self.retry = {}  # job_id -> ids that failed in an earlier session
        before = {}
        if previous:
            for name in ("out", "logs"):
                if (previous / name).is_dir():
                    shutil.copytree(previous / name, work / name, dirs_exist_ok=True)
            before = json.loads((previous / "progress.json").read_text(encoding="utf-8"))
        self.out.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(exist_ok=True)
        self.number = before.get("session", 0) + 1
        self.streak = before.get("streak", 0) + 1 if before.get("build") == build else 1
        open_jobs = [p for p in sorted(self.out.glob("*.jsonl")) if not self.is_done(p.stem) and p.exists()]
        self.calls0 = self.calls()
        self.done0 = len(list(self.out.glob("*.done")))
        for path in open_jobs:
            self._clean(path)

    def _path(self, job_id, suffix):
        return self.out / f"{job_id}{suffix}"

    def rows(self, job_id):
        path = self._path(job_id, ".jsonl")
        return parse(path.read_bytes()) if path.exists() else []

    def calls(self):
        return sum(r.get("attempt", 1) for p in self.out.glob("*.jsonl") for r in parse(p.read_bytes()))

    def _write(self, path, rows):
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(b"".join(self._line(r) for r in rows))
        tmp.replace(path)

    @staticmethod
    def _line(row):
        return json.dumps(row, ensure_ascii=False).encode() + b"\n"

    def _clean(self, path):
        """Drop a half-written line, and first-time errors so that they run once more."""
        rows = parse(path.read_bytes())
        again = {r["id"] for r in rows if r.get("error") and r.get("attempt", 1) == 1}
        self.retry[path.stem] = again
        self._write(path, [r for r in rows if r["id"] not in again])

    # --- time
    def elapsed(self) -> float:
        return self.offset + self.clock()

    def remaining(self) -> float:
        return END - self.elapsed()

    def can_start(self, estimate_s: float) -> bool:
        return not self.closed and self.elapsed() + estimate_s < STOP

    # --- jobs
    def is_done(self, job_id: str) -> bool:
        done, path = self._path(job_id, ".done"), self._path(job_id, ".jsonl")
        if not done.exists():
            return False
        try:
            mark = json.loads(done.read_text(encoding="utf-8"))
            raw = path.read_bytes()
            if mark["sha256"] == hashlib.sha256(raw).hexdigest() and mark["rows"] == raw.count(b"\n"):
                planned = self.jobs.get(job_id)
                if planned is None or [r["id"] for r in parse(raw)] == planned:
                    return True
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.warnings.append(f"{job_id}: .done does not match its file or the planned rows, running it again")
        path.unlink(missing_ok=True)
        done.unlink()
        return False

    def finish(self, job_id: str) -> None:
        """Mark the job done; leave it open when a row is missing or a first-time error is left."""
        with self.lock:
            if self.closed:
                raise Stop
            rows = {r["id"]: r for r in self.rows(job_id)}
            ids = self.jobs[job_id]
            if any(i not in rows or (rows[i].get("error") and rows[i].get("attempt", 1) == 1) for i in ids):
                return
            path = self._path(job_id, ".jsonl")
            self._write(path, [rows[i] for i in ids])  # retried rows go back to their place
            mark = {"rows": len(ids), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            self._path(job_id, ".done").write_text(json.dumps(mark), encoding="utf-8")

    def plan(self, job_id, rows):
        """Count the job as left to do, even if this session never reaches it."""
        self.jobs[job_id] = [r["id"] for r in rows]

    def run_job(self, job_id, rows, call, expected=()) -> bool:
        """call(row) -> dict for each row that has no result yet. True when the job is done.

        Exceptions listed in `expected` are results: stored as "failed", never retried.
        One with a true `mid_run` is never a result: the server that was working is gone, so the caller restarts it.
        """
        self.plan(job_id, rows)
        if self.is_done(job_id):
            return True
        have = {r["id"] for r in self.rows(job_id)}
        for row in rows:
            if row["id"] in have:
                continue
            if not self.can_start(0):
                raise Stop
            try:
                result = call(row)
            except expected as e:
                if getattr(e, "mid_run", False):
                    raise
                result = {"failed": f"{type(e).__name__}: {e}"}
            except (OSError, ValueError, KeyError) as e:  # network, timeout, malformed reply
                result = {"error": f"{type(e).__name__}: {e}"}
            if row["id"] in self.retry.get(job_id, ()):
                result = {**result, "attempt": 2}
            with self.lock:
                if self.closed:
                    raise Stop
                with self._path(job_id, ".jsonl").open("ab") as f:  # closed = on disk, row by row
                    f.write(self._line({"id": row["id"], **result}))
        self.finish(job_id)
        return self.is_done(job_id)

    def add_server(self, server):
        """close() stops it. A server that comes up after close() is stopped here."""
        with self.lock:
            if not self.closed:
                self.servers.append(server)
                return
        server.stop()
        raise Stop

    # --- run and close
    def run(self, work, poll=0.5) -> None:
        """Run work() in a thread; this thread is the watchdog, so a hung call cannot stop the save."""

        def body():
            try:
                work()
                self.returned = True
            except Stop:
                pass
            except BaseException:
                self.error = traceback.format_exc()

        thread = threading.Thread(target=body, daemon=True)
        thread.start()
        while thread.is_alive() and self.elapsed() < PACK:
            thread.join(poll)
        self.close()

    def close(self) -> None:
        with self.lock:
            if self.closed:
                return
            self.closed = True
        for server in self.servers:
            try:
                server.stop()
            except Exception as e:  # never lose results because a server will not die
                self.warnings.append(f"server stop: {e!r}")
        left = sum(not self.is_done(j) for j in self.jobs)
        if not self.returned:
            left = max(left, 1)  # jobs not planned yet
        done = len(list(self.out.glob("*.done")))
        progress = {
            "finished": left == 0,
            "left": left,
            "done": done,
            "progressed": self.calls() > self.calls0 or done > self.done0,
            "session": self.number,
            "streak": self.streak,
            "build": self.build,
            "error": self.error,
            "warnings": self.warnings,
        }
        text = json.dumps(progress, ensure_ascii=False, indent=1)
        with zipfile.ZipFile(self.work / "results.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for path in sorted([*self.out.iterdir(), *self.logs.iterdir(), *self.work.glob("env.json")]):
                z.write(path, path.relative_to(self.work).as_posix())
            z.writestr("progress.json", text)
        (self.work / "progress.json").write_text(text, encoding="utf-8")
