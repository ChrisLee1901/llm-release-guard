import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path[:0] = [str(ROOT / "kaggle"), str(ROOT / "kaggle" / "src"), str(ROOT / "scripts")]

import build_notebooks  # noqa: E402
import canary  # noqa: E402
import phase0  # noqa: E402
import run  # noqa: E402
from lrg.run.prompt import Examples  # noqa: E402
from lrg.run.runner import load_split  # noqa: E402
from lrg.serve import controller, gateway  # noqa: E402

FAKE = [sys.executable, str(ROOT / "tests/fakes/llama.py")]


def fake_fetch(model, models):
    models.mkdir(parents=True, exist_ok=True)
    (models / model["file"]).write_bytes(b"")


@pytest.fixture(scope="module")
def index():
    return Examples(load_split("examples", ROOT))


@pytest.fixture
def play(tmp_path, monkeypatch, index):
    monkeypatch.setattr("lrg.run.server.verified", lambda model, path: path)
    for module in (controller, gateway):
        monkeypatch.setattr(module, "Examples", lambda rows: index)  # building it takes seconds
    monkeypatch.setattr(run, "build_splits", lambda specs, root: None)  # it downloads
    # 100 rows a look are enough for min_samples and keep the test short
    monkeypatch.setattr(canary, "load_split", lambda name, root: load_split(name, root)[:100])

    def go(work="w", previous=None, elapsed0=0):
        phase0.main(FAKE, {"build": "b1", "gpus": ["fake"]}, tmp_path, tmp_path / work, previous, elapsed0=elapsed0,
                    pipeline=lambda *a: canary.pipeline(*a, fetch=fake_fetch))
        return tmp_path / work, json.loads((tmp_path / work / "progress.json").read_text("utf-8"))

    return go


def test_two_canaries_end_to_end_and_are_not_run_twice(play, monkeypatch):
    work, progress = play()
    assert progress["finished"] and progress["error"] is None and not progress["warnings"] and progress["done"] == 2
    with zipfile.ZipFile(work / "results.zip") as z:
        names = set(z.namelist())
        summaries = {n: json.loads(z.read(f"out/{n}.summary.json")) for n in canary.CANARIES}
    for name in canary.CANARIES:
        assert {f"out/{name}.{s}" for s in ("store.sqlite", "events.json", "probes.json")} <= names
    good, bad = summaries["rerun"], summaries["bad-half-labels"]
    assert good["decision"] == "PROMOTE" and good["rollback"] is None and good["traffic"]["label"] == "simulated"
    assert good["releases"]["stable"]["release_id"] != good["releases"]["canary"]["release_id"]
    assert bad["decision"] == "ROLLBACK" and bad["rollback"]["verified"] and bad["rollback"]["seconds"] >= 0
    assert bad["latency_p95_ms"]["probes"] == {"stable": 150.0, "canary": 150.0}

    monkeypatch.setattr(canary.local, "run", lambda *a, **kw: pytest.fail("a finished canary ran again"))
    second, progress = play("w2", work)
    assert progress["finished"] and (second / "out/rerun.summary.json").exists()


def test_a_canary_that_fails_is_left_open_and_the_other_runs(play, monkeypatch):
    real = canary.local.run

    def local_run(contract, stable, release, *args, **kw):
        if release.name == "stable-rerun":
            raise OSError("no GPU")
        return real(contract, stable, release, *args, **kw)

    monkeypatch.setattr(canary.local, "run", local_run)
    work, progress = play()
    assert not progress["finished"] and progress["left"] == 1 and progress["done"] == 1 and progress["error"] is None
    assert "no GPU" in progress["warnings"][0] and not list((work / "out").glob("*rerun*"))


def test_no_canary_starts_without_time_for_all_of_it(play, monkeypatch):
    monkeypatch.setattr(canary.local, "run", lambda *a, **kw: pytest.fail("started"))
    _, progress = play(elapsed0=11 * 3600 + 20 * 60 - canary.ESTIMATE_S + 1)
    assert progress["left"] == 2 and progress["done"] == 0


def test_notebook_matches_sources(tmp_path):
    built = build_notebooks.build_canary()
    assert (ROOT / "kaggle" / "canary.ipynb").read_text(encoding="utf-8") == built
    assert len(built.encode()) < build_notebooks.LIMIT
    cells = [c["source"] for c in json.loads(built)["cells"]]
    for source in cells:
        compile(source, "cell", "exec")
    path = list(sys.path)
    try:
        exec(cells[0].replace("'/kaggle/temp/lrg'", repr(str(tmp_path))))
    finally:
        sys.path[:] = path
    for name in ("src/lrg/serve/local.py", "kaggle/src/canary.py", "kaggle/src/run.py"):
        assert (tmp_path / name).read_text("utf-8") == (ROOT / name).read_text("utf-8")
    stable, canaries = canary.releases(tmp_path)  # every release file is in the notebook
    assert stable.name == "stable" and set(canaries) == set(canary.CANARIES)
