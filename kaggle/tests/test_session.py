import json
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

import session  # noqa: E402
from session import Session, Stop  # noqa: E402

ROWS = [{"id": str(i), "input": f"câu {i}"} for i in range(100)]
H = 3600


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeServer:
    """Deterministic replies; each call takes `cost` seconds of fake time."""

    def __init__(self, clock=None, cost=1.0, fail=()):
        self.clock, self.cost, self.fail = clock or Clock(), cost, set(fail)
        self.calls, self.stopped = [], False

    def __call__(self, row):
        self.calls.append(row["id"])
        self.clock.t += self.cost
        if row["id"] in self.fail:
            raise ConnectionError("boom")
        return {"output": row["input"].upper()}

    def stop(self):
        self.stopped = True


def progress(work):
    return json.loads((work / "progress.json").read_text(encoding="utf-8"))


def play(work, previous, server, jobs=("job",), elapsed0=0.0, build="b1"):
    s = Session(work, previous, clock=server.clock, elapsed0=elapsed0, build=build)
    s.add_server(server)
    s.run(lambda: [s.run_job(j, ROWS, server) for j in jobs], poll=0.01)
    return s


def ids(work, job="job"):
    return [json.loads(line)["id"] for line in (work / "out" / f"{job}.jsonl").read_text("utf-8").splitlines()]


def test_no_new_call_after_1120_and_everything_is_saved(tmp_path):
    server = FakeServer(Clock(500.0))
    play(tmp_path, None, server, elapsed0=11 * H + 20 * 60 - 30)
    assert len(server.calls) == 30
    assert server.stopped and server.clock.t - 500 < 11.5 * H
    assert progress(tmp_path)["left"] == 1 and not progress(tmp_path)["finished"]
    with zipfile.ZipFile(tmp_path / "results.zip") as z:
        assert z.namelist() == ["out/job.jsonl", "progress.json"]


def test_can_start_and_remaining(tmp_path):
    clock = Clock(7.0)
    s = Session(tmp_path, None, clock=clock, elapsed0=11 * H)
    assert s.remaining() == 1800
    assert s.can_start(1199) and not s.can_start(1200)
    clock.t += 1200
    assert not s.can_start(0) and s.remaining() == 600


def test_hung_call_is_packed_before_1130(tmp_path):
    clock, release, hung = Clock(), threading.Event(), threading.Event()

    class Hung(FakeServer):
        def __call__(self, row):
            if row["id"] == "3":
                clock.t = 11 * H + 25 * 60
                hung.set()
                release.wait(20)  # not freed by stop(): the worst case
            return super().__call__(row)

    server = Hung(clock)
    threading.Thread(target=lambda: (hung.wait(20), setattr(clock, "t", session.PACK)), daemon=True).start()
    s = play(tmp_path, None, server)
    assert s.remaining() > 0 and server.stopped
    before = (tmp_path / "out" / "job.jsonl").read_bytes()
    assert ids(tmp_path) == ["0", "1", "2"] and progress(tmp_path)["left"] == 1
    release.set()  # the late reply must not be written after the save
    time.sleep(0.2)
    assert (tmp_path / "out" / "job.jsonl").read_bytes() == before


def test_resume_calls_only_missing_rows(tmp_path):
    first = FakeServer()
    play(tmp_path / "a", None, first, elapsed0=session.STOP - 40)
    second = FakeServer()
    play(tmp_path / "b", tmp_path / "a", second)
    assert len(first.calls) == 40 and len(second.calls) == 60
    assert ids(tmp_path / "b") == [r["id"] for r in ROWS]
    p = progress(tmp_path / "b")
    assert (p["finished"], p["left"], p["session"], p["streak"], p["progressed"]) == (True, 0, 2, 2, True)


def test_done_job_makes_no_call_and_bad_hash_runs_again(tmp_path):
    play(tmp_path / "a", None, FakeServer())
    again = FakeServer()
    play(tmp_path / "b", tmp_path / "a", again, build="b2")
    assert again.calls == [] and progress(tmp_path / "b")["finished"]
    assert progress(tmp_path / "b")["streak"] == 1 and not progress(tmp_path / "b")["progressed"]
    path = tmp_path / "b" / "out" / "job.jsonl"
    path.write_bytes(path.read_bytes().replace(b"99", b"98", 1))
    third = FakeServer()
    play(tmp_path / "c", tmp_path / "b", third)
    assert len(third.calls) == 100
    p = progress(tmp_path / "c")
    assert p["finished"] and p["progressed"] and "job" in p["warnings"][0]


def test_done_with_other_ids_runs_again(tmp_path):
    s = Session(tmp_path, None, clock=Clock(), elapsed0=0)
    assert s.run_job("job", ROWS[:3], FakeServer())
    server = FakeServer()
    assert s.run_job("job", ROWS[:4], server)
    assert len(server.calls) == 4 and len(ids(tmp_path)) == 4 and "job" in s.warnings[0]


def test_half_written_last_line_is_dropped_and_called_again(tmp_path):
    play(tmp_path / "a", None, FakeServer(), elapsed0=session.STOP - 5)
    path = tmp_path / "a" / "out" / "job.jsonl"
    path.write_bytes(path.read_bytes()[:-9])
    server = FakeServer()
    play(tmp_path / "b", tmp_path / "a", server)
    assert server.calls[0] == "4" and len(server.calls) == 96
    assert ids(tmp_path / "b") == [r["id"] for r in ROWS]


def test_three_sessions_equal_one(tmp_path):
    play(tmp_path / "one", None, FakeServer())
    previous = None
    for name, seconds in (("a", 33), ("b", 41), ("c", 1000)):
        play(tmp_path / name, previous, FakeServer(), elapsed0=session.STOP - seconds)
        previous = tmp_path / name
    for file in ("job.jsonl", "job.done"):
        assert (tmp_path / "c" / "out" / file).read_bytes() == (tmp_path / "one" / "out" / file).read_bytes()


def test_error_row_is_retried_once_in_the_next_session(tmp_path):
    play(tmp_path / "a", None, FakeServer(fail=["7"]))
    assert progress(tmp_path / "a")["left"] == 1
    second = FakeServer(fail=["7"])
    play(tmp_path / "b", tmp_path / "a", second)
    assert second.calls == ["7"]
    p = progress(tmp_path / "b")
    assert p["finished"] and p["progressed"]
    assert ids(tmp_path / "b") == [r["id"] for r in ROWS]  # back in its place
    row = json.loads((tmp_path / "b" / "out" / "job.jsonl").read_text("utf-8").splitlines()[7])
    assert row["attempt"] == 2 and "boom" in row["error"]


def test_crash_still_closes_and_reports_the_error(tmp_path):
    s = Session(tmp_path, None, clock=Clock(), elapsed0=0)
    s.run(lambda: 1 / 0, poll=0.01)
    p = progress(tmp_path)
    assert "ZeroDivisionError" in p["error"] and not p["finished"] and (tmp_path / "results.zip").exists()


def test_server_up_after_close_is_stopped(tmp_path):
    s = Session(tmp_path, None, clock=Clock(), elapsed0=0)
    s.close()
    server = FakeServer()
    with pytest.raises(Stop):
        s.add_server(server)
    assert server.stopped


def test_session_age_falls_back_to_five_minutes(monkeypatch):
    def missing(*a, **k):
        raise FileNotFoundError

    monkeypatch.setattr(session.subprocess, "run", missing)
    assert session.session_age() == 300
