import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path[:0] = [str(ROOT / "kaggle"), str(ROOT / "kaggle" / "src"), str(ROOT / "scripts")]

import build_notebooks  # noqa: E402
import drill  # noqa: E402
import drills  # noqa: E402
import phase0  # noqa: E402
import run  # noqa: E402
from lrg.serve.store import Store  # noqa: E402

FAKE = [sys.executable, str(ROOT / "tests/fakes/llama.py")]
NAMES = [d.name for d in drill.DRILLS]


def fake_fetch(model, models):
    models.mkdir(parents=True, exist_ok=True)
    (models / model["file"]).write_bytes(b"")


@pytest.fixture
def play(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "build_splits", lambda specs, root: None)  # it downloads

    def go(work="w", previous=None, elapsed0=0):
        phase0.main(FAKE, {"build": "b1", "gpus": ["fake"]}, tmp_path, tmp_path / work, previous, elapsed0=elapsed0,
                    pipeline=lambda *a: drills.pipeline(*a, fetch=fake_fetch))
        return tmp_path / work, json.loads((tmp_path / work / "progress.json").read_text("utf-8"))

    return go


def stub(monkeypatch, broken=(), decision=None, acted=True):
    """run_drill that only writes its three files, so that the job handling is what is tested."""
    ran = []

    def run_drill(d, driver, out, inputs, *, models, **kw):
        ran.append(d.name)
        assert models == "real" and len(inputs) == 100
        if d.name in broken:
            (driver.work / "store.sqlite").write_bytes(b"")
            raise RuntimeError("the controller exited with 3")
        out.mkdir(parents=True, exist_ok=True)
        for suffix in ("summary.json", "events.json", "store.sqlite"):
            (out / f"{d.name}.{suffix}").write_text("{}", encoding="utf-8")
        verdict = (decision or {}).get(d.name) or ("PAUSE" if d.name == "kill-both" else "HOLD")
        acted_at = {"utc": "now"} if d.act and acted else None
        return {"actual": {"decision": verdict}, "acted_at": acted_at, "as_expected": False, "problems": ["x"]}

    monkeypatch.setattr(drill, "run_drill", run_drill)
    return ran


def test_one_job_per_drill_and_an_unexpected_verdict_is_a_result(play, monkeypatch):
    ran = stub(monkeypatch)
    work, progress = play()
    assert ran == NAMES and progress["finished"] and progress["done"] == 6 and progress["error"] is None
    with zipfile.ZipFile(work / "results.zip") as z:
        for name in NAMES:
            assert {f"out/{name}.{s}" for s in ("summary.json", "events.json", "store.sqlite")} <= set(z.namelist())
    ran.clear()
    _, progress = play("w2", work)
    assert progress["finished"] and ran == []


def test_a_broken_drill_stays_open(play, monkeypatch):
    ran = stub(monkeypatch, broken=("kill-both",))
    work, progress = play()
    assert not progress["finished"] and progress["left"] == 1 and ran.count("kill-both") == 2
    stub(monkeypatch)
    _, progress = play("w2", work)
    assert progress["finished"]


def test_no_drill_starts_without_time_for_it(play, monkeypatch):
    ran = stub(monkeypatch)
    _, progress = play(elapsed0=11 * 3600 + 20 * 60 - 60)
    assert ran == [] and progress["left"] == 6


def test_notebook_matches_sources(tmp_path):
    built = build_notebooks.build_drill()
    assert (ROOT / "kaggle" / "drill.ipynb").read_text(encoding="utf-8") == built
    assert len(built.encode()) < build_notebooks.LIMIT
    cells = [c["source"] for c in json.loads(built)["cells"]]
    for source in cells:
        compile(source, "cell", "exec")
    path = list(sys.path)
    try:
        exec(cells[0].replace("'/kaggle/temp/lrg'", repr(str(tmp_path))))
    finally:
        sys.path[:] = path
    needed = ("scripts/drill.py", "scripts/drill_controller.py", "scripts/slow.py", "kaggle/src/drills.py",
              "kaggle/src/canary.py", "src/lrg/cli.py", drill.RERUN, *(d.canary for d in drill.DRILLS))
    for name in needed:
        assert (tmp_path / name).read_text("utf-8") == (ROOT / name).read_text("utf-8")


def test_the_cli_runs_from_the_notebook_sources_without_package_metadata(tmp_path):
    cells = [c["source"] for c in json.loads(build_notebooks.build_drill())["cells"]]
    path = list(sys.path)
    try:
        exec(cells[0].replace("'/kaggle/temp/lrg'", repr(str(tmp_path))))
    finally:
        sys.path[:] = path
    store = Store(tmp_path / "db")
    store.set_stable("000000000000")
    store.close()

    def lrg(*args):
        # -S: no site-packages, so neither the installed package nor its metadata can be found, as in a notebook
        return subprocess.run(
            [sys.executable, "-S", "-c", "from lrg.cli import main; main()", *args], cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(tmp_path / "src")}, capture_output=True, text=True, encoding="utf-8")

    version = lrg("--version")
    assert version.returncode == 0 and version.stdout.strip() == "unknown", version.stderr
    status = lrg("canary", "status", "--db", "db")
    assert status.returncode == 0 and json.loads(status.stdout)["stable_id"] == "000000000000", status.stderr


def test_a_pause_nobody_expected_leaves_the_drill_open(play, monkeypatch):
    stub(monkeypatch, decision={"half-labels": "PAUSE"})
    work, progress = play()
    assert not progress["finished"] and progress["left"] == 1
    assert "half-labels" in str(progress["warnings"]) and "PAUSE" in str(progress["warnings"])


def test_a_drill_that_never_acted_stays_open(play, monkeypatch):
    stub(monkeypatch, acted=False)
    _, progress = play()
    assert progress["left"] == sum(bool(d.act) for d in drill.DRILLS) == 3


def test_a_server_that_does_not_become_ready_is_stopped(play, monkeypatch):
    stopped = []

    class Dead:
        def __init__(self, release, port, **options):
            self.port = port

        def wait(self):
            raise RuntimeError("never ready")

        def stop(self):
            stopped.append(self.port)

    def run_drill(d, driver, out, inputs, **kw):
        driver.server("stable", None, 1234, driver.work / "x.log")

    monkeypatch.setattr(drills, "Server", Dead)
    monkeypatch.setattr(drill, "run_drill", run_drill)
    _, progress = play()
    assert stopped == [1234] * 12 and progress["left"] == 6
