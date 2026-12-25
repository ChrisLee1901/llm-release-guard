import json
import sys
from pathlib import Path
from subprocess import CompletedProcess

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))

import kaggle_run  # noqa: E402

BUILD = json.loads((Path(__file__).parents[1] / "phase0.ipynb").read_text("utf-8"))["metadata"]["lrg_build"]


def session(number, left=0, **kw):
    return {"finished": left == 0, "left": left, "session": number, "streak": number, "build": BUILD,
            "progressed": True, "error": None, "warnings": [], **kw}


class FakeKaggle:
    """`plan` is how each pushed session ends: progress.json, or a status such as ERROR."""

    def __init__(self, plan=()):
        self.plan, self.pushes = list(plan), []
        self.quota_left = "28.98h"
        self.tags = ""  # what git ls-remote prints
        self.kernels = {}  # slug -> [end, polls left]

    def __call__(self, cmd, **kw):
        if cmd[0] == "git":
            return CompletedProcess(cmd, 0, self.tags, "")
        assert cmd[:2] == ["uvx", "kaggle"]
        code, out = getattr(self, "_".join(cmd[2:4]).replace("-", "_"))(*cmd[4:])
        return CompletedProcess(cmd, code, out, "")

    def config_view(self):
        return 0, "- username: me\n- auth_method: OAUTH\n"

    def quota__v(self):
        return 0, f"resource,used,remaining,total,refreshAt\nGPU,1h,{self.quota_left},30.00h,2026-12-26T00:00:00\nTPU,0h,20.00h,20.00h,x\n"

    def kernels_push(self, flag, folder, *rest):
        assert flag == "-p" and list(rest) == ["--accelerator", "NvidiaTeslaT4"]
        meta = json.loads((Path(folder) / "kernel-metadata.json").read_text("utf-8"))
        assert meta["is_private"] and meta["enable_internet"] and (Path(folder) / meta["code_file"]).exists()
        self.pushes.append((meta["id"], meta["kernel_sources"]))
        self.kernels[meta["id"]] = [self.plan.pop(0), 2]
        return 0, "Kernel version 7 successfully pushed.  Please check progress at https://x"

    def kernels_status(self, kernel):
        kernel = kernel.removesuffix("/7")
        if kernel not in self.kernels:
            return 1, f"Cannot access kernel '{kernel}' (Permission 'kernels.get' was denied)."
        entry = self.kernels[kernel]
        entry[1] -= 1
        end = "RUNNING" if entry[1] >= 0 else entry[0] if isinstance(entry[0], str) else "COMPLETE"
        return 0, f'{kernel} has status "KernelWorkerStatus.{end}"'

    def kernels_output(self, kernel, flag, folder, *rest):
        end = self.kernels[kernel.removesuffix("/7")][0]
        (Path(folder) / "progress.json").write_text(json.dumps(end), "utf-8")
        (Path(folder) / "results.zip").write_bytes(b"zip")
        return 0, ""

    def kernels_logs(self, kernel):
        return 0, "Traceback: boom"


@pytest.fixture
def start(tmp_path, monkeypatch):
    def go(fake, *args, **kw):
        monkeypatch.setattr(kaggle_run, "RUNS", tmp_path)
        monkeypatch.setattr(kaggle_run.time, "sleep", lambda s: None)
        monkeypatch.setattr(kaggle_run.subprocess, "run", fake)
        kaggle_run.run(*(args or ("phase0",)), **kw)

    return go


def test_second_session_uses_the_other_notebook_and_mounts_the_first(start, tmp_path):
    fake = FakeKaggle([session(1, left=3), session(2, left=1), session(3)])
    start(fake)
    a, b = "me/lrg-phase0-a", "me/lrg-phase0-b"
    assert fake.pushes == [(a, []), (b, [a]), (a, [b])]
    assert (tmp_path / "phase0" / "a" / "results.zip").exists()
    start(fake)  # already finished: nothing new
    assert len(fake.pushes) == 3


def test_running_session_is_followed_not_pushed_again(start):
    fake = FakeKaggle()
    fake.kernels = {"me/lrg-phase0-a": [session(1, left=2), -1], "me/lrg-phase0-b": [session(2), 3]}
    start(fake)
    assert fake.pushes == []


def test_failed_notebook_downloads_the_log(start, tmp_path):
    with pytest.raises(SystemExit, match="ERROR"):
        start(FakeKaggle(["ERROR"]))
    assert "boom" in (tmp_path / "phase0" / "a" / "error.log").read_text("utf-8")


def test_error_inside_the_session_stops_then_a_new_run_retries(start):
    fake = FakeKaggle([session(1, left=2, error="ServerDied", progressed=False), session(2)])
    with pytest.raises(SystemExit, match="retry"):
        start(fake)
    start(fake)
    assert fake.pushes[1] == ("me/lrg-phase0-b", ["me/lrg-phase0-a"])


def test_no_progress_or_four_sessions_stop(start):
    fake = FakeKaggle([session(1, left=2), session(2, left=2, progressed=False)])
    with pytest.raises(SystemExit, match="no progress"):
        start(fake)
    fake = FakeKaggle([session(i, left=9 - i) for i in range(1, 9)])
    with pytest.raises(SystemExit, match="4 sessions"):
        start(fake)
    assert len(fake.pushes) == 4


def test_new_build_runs_even_after_a_finished_one(start):
    fake = FakeKaggle([session(6, streak=1)])
    fake.kernels = {"me/lrg-phase0-a": [session(4, build="old"), -1], "me/lrg-phase0-b": [session(5, build="old"), -1]}
    start(fake)
    assert fake.pushes == [("me/lrg-phase0-a", ["me/lrg-phase0-b"])]


@pytest.mark.parametrize(("left", "message"), [("1.99h", "1.99 h.*2026-12-26"), ("?", "quota")])
def test_low_or_unreadable_quota_never_pushes(start, left, message):
    fake = FakeKaggle([session(1)])
    fake.quota_left = left
    with pytest.raises(SystemExit, match=message):
        start(fake)
    assert fake.pushes == []


def test_unreadable_status_never_pushes(start, monkeypatch):
    fake = FakeKaggle()
    monkeypatch.setattr(fake, "kernels_status", lambda kernel: (1, "connection reset"), raising=False)
    with pytest.raises(SystemExit, match="no status"):
        start(fake)
    assert fake.pushes == []


EXPERIMENT = json.loads((Path(__file__).parents[1] / "experiment.ipynb").read_text("utf-8"))["metadata"]["lrg_build"]


def test_the_pilot_of_the_experiment_is_never_mounted_by_the_full_run(start, tmp_path):
    fake = FakeKaggle([session(1, build=EXPERIMENT + "-pilot"), session(1, build=EXPERIMENT)])
    with pytest.raises(SystemExit, match="protocol-v1 is not on origin"):
        start(fake, "experiment", pilot=True)
    assert fake.pushes == []
    fake.tags = f"{'b' * 40}\trefs/tags/protocol-v1\n{'a' * 40}\trefs/tags/protocol-v1^{{}}\n"
    assert kaggle_run.protocol_commit() == "a" * 40
    start(fake, "experiment", pilot=True)
    start(fake, "experiment", pilot=True)  # finished: nothing new
    start(fake, "experiment")
    assert fake.pushes == [("me/lrg-experiment-pilot-a", []), ("me/lrg-experiment-a", [])]
    assert all((tmp_path / folder / "a/results.zip").exists() for folder in ("experiment", "experiment-pilot"))


def test_the_experiment_needs_more_quota(start):
    fake = FakeKaggle([session(1)])
    fake.quota_left, fake.tags = "3.99h", f"{'a' * 40}\trefs/tags/protocol-v1\n"
    with pytest.raises(SystemExit, match="need 4.0 h"):
        start(fake, "experiment")
    assert fake.pushes == []
