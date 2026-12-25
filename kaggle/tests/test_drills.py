import json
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


def stub(monkeypatch, broken=()):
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
        return {"actual": {"decision": "HOLD"}, "as_expected": False, "problems": ["x"]}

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
