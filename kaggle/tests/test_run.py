import json
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path[:0] = [str(ROOT / "kaggle"), str(ROOT / "kaggle" / "src"), str(ROOT / "scripts")]

import build_notebooks  # noqa: E402
import check_run  # noqa: E402
import phase0  # noqa: E402
import run  # noqa: E402
import session  # noqa: E402

FAKE = [sys.executable, str(ROOT / "tests/fakes/llama.py")]
SPLIT = {"qa-short": "xquad", "summary-free": "wikilingua", "tool-call": "bfcl", "qa-short-v2": "xquad600",
         "summary-free-v2": "wikilingua300", "tool-call-v2": "bfcl300"}
QA = [
    {"release": "releases/qa-short/stable.toml", "split": "xquad"},
    {"release": "releases/qa-short/stable.toml", "split": "xquad", "rerun": True},
    {"release": "releases/qa-short/bad-no-context.toml", "split": "xquad"},
]


def fake_fetch(model, models):
    models.mkdir(parents=True, exist_ok=True)
    (models / model["file"]).write_bytes(b"")
    return models / model["file"]


@pytest.fixture
def play(tmp_path, monkeypatch):
    monkeypatch.setattr("lrg.run.server.verified", lambda model, path: path)

    def go(specs, work="w", previous=None, fetch=fake_fetch, **kw):
        env = {"build": "b1"}
        phase0.main(FAKE, env, tmp_path, tmp_path / work, previous, elapsed0=0,
                    pipeline=lambda *a: run.pipeline(*a, specs=specs, fetch=fetch), **kw)
        return tmp_path / work, json.loads((tmp_path / work / "progress.json").read_text("utf-8"))

    return go


def test_notebook_matches_sources(tmp_path):
    built = build_notebooks.build_run()
    assert (ROOT / "kaggle" / "run.ipynb").read_text(encoding="utf-8") == built
    cells = [c["source"] for c in json.loads(built)["cells"]]
    for source in cells:
        compile(source, "cell", "exec")
    path = list(sys.path)
    try:
        exec(cells[0].replace("'/kaggle/temp/lrg'", repr(str(tmp_path))))
    finally:
        sys.path[:] = path
    for name in ("src/lrg/core/gate.py", "src/lrg/run/prompt.py", "kaggle/src/run.py", "scripts/build_data.py"):
        assert (tmp_path / name).read_text("utf-8") == (ROOT / name).read_text("utf-8")
    for spec in run.load_jobs(tmp_path):  # every file a job names is in the notebook
        release = run.load_release(tmp_path / spec["release"])
        assert run.release_id(release, tmp_path) == run.release_id(run.load_release(ROOT / spec["release"]), ROOT)
    assert not list((tmp_path / "data").rglob("*.jsonl"))


def test_job_list_covers_selftest_and_replay():
    jobs = {(s["release"], run.part(s)) for s in run.load_jobs()}
    assert run.load_jobs()[0] == {"release": "releases/massive-json/stable.toml", "split": "smoke"}
    for contract in set((ROOT / "contracts").glob("*.toml")) - {ROOT / "contracts/ci-massive.toml"}:
        split = SPLIT.get(contract.stem, "offline")
        stable = f"releases/{contract.stem}/stable.toml"
        known_bad = check_run.load_contract(contract).known_bad
        assert {(stable, split), (stable, f"{split}-rerun"), (known_bad, split)} <= jobs
    assert len(jobs) == len(run.load_jobs())
    for path in (ROOT / "releases").glob("*/*.toml"):
        if path.stem != "anchor" and path.parent.name != "ci":
            split = SPLIT.get(path.parent.name, "offline")
            assert (path.relative_to(ROOT).as_posix(), split) in jobs
    # an anchor that asks what stable asks has stable's results; once the two differ it needs jobs of its own
    for path in (ROOT / "releases").glob("*/anchor.toml"):
        anchor, stable = (run.load_release(p) for p in (path, path.with_name("stable.toml")))
        if replace(anchor, name=stable.name) != stable:
            assert {s for r, s in jobs if r.endswith(f"{path.parent.name}/stable.toml")} <= {
                s for r, s in jobs if r.endswith(f"{path.parent.name}/anchor.toml")
            }


def test_jobs_of_the_first_run_keep_their_ids():
    """The next session mounts the v0.1 output: a changed id would run the job again and orphan its result."""
    recorded = json.loads((ROOT / "kaggle/tests/v01_job_ids.json").read_text("utf-8"))
    # the WikiLingua text is not in the repository
    specs = [s for s in run.load_jobs()[:22] if (ROOT / f"data/splits/{s['split']}.jsonl").exists()]
    assert len(specs) >= 19 and {j.id for j in run.plan(specs)} <= set(recorded) and len(recorded) == 22


def test_v2_tool_calls_from_the_run_to_the_verdicts(play, tmp_path, capsys):
    folder = "releases/tool-call-v2"
    names = ("stable", "bad-renamed-tool", "bad-q2", "good-reworded")
    specs = [{"release": f"{folder}/{n}.toml", "split": "bfcl300"} for n in names]
    specs.insert(1, {**specs[0], "rerun": True})
    work, progress = play(specs)
    assert progress["finished"] and progress["error"] is None
    check_run.main(work / "results.zip", tmp_path / "files", specs)
    out = capsys.readouterr().out
    assert "selftest qua" in out
    assert "tool-call-v2/bad-q2 bfcl300: ROLLBACK (worse:call), bắt được" in out
    # the fake server ignores the wording, so this harmless release tests nothing and must say so
    assert "tool-call-v2/good-reworded bfcl300: PROMOTE (not_worse), không thử được gì" in out
    row = json.loads((tmp_path / "files/tool-call-v2/stable.bfcl300.jsonl").read_text("utf-8").splitlines()[-1])
    assert len(row["expected"]) == len(row["tool_calls"]) > 1 and row["slices"] == ["parallel_multiple"]


def test_run_then_selftest_on_the_fake_server(play, tmp_path, capsys):
    work, progress = play(QA)
    assert progress["finished"] and progress["error"] is None
    code = check_run.main(work / "results.zip", tmp_path / "files", QA)
    out = capsys.readouterr().out
    assert "selftest qua" in out
    assert code == 1  # the Phase 0 comparison is missing from this job list
    assert len((tmp_path / "files/qa-short/stable.xquad.jsonl").read_text("utf-8").splitlines()) == 100


def test_next_session_calls_only_what_is_missing(play, tmp_path):
    first, progress = play(QA[:1])
    job = next((first / "out").glob("*.jsonl"))
    whole = job.read_bytes()
    job.write_bytes(b"\n".join(whole.split(b"\n")[:40]) + b"\n")
    job.with_suffix(".done").unlink()
    second, progress = play(QA[:1], "w2", first)
    assert progress["finished"] and progress["session"] == 2
    rows = [json.loads(x) for x in (second / "out" / job.name).read_text("utf-8").splitlines()]
    assert len(rows) == 100 and rows[:40] == [json.loads(x) for x in whole.splitlines()[:40]]


def test_a_difference_from_phase0_stops_before_the_other_jobs(play):
    # the fake server does not answer like Qwen
    work, progress = play([{"release": "releases/massive-json/stable.toml", "split": "smoke"}, *QA])
    assert not progress["finished"] and "output khác Phase 0" in progress["error"]
    assert len(list((work / "out").glob("*.jsonl"))) == 1


def test_phase0_reference_is_the_downloaded_result():
    archive = ROOT / "runs/phase0/a/results.zip"
    if not archive.exists():
        pytest.skip("runs/ is not in git")
    with zipfile.ZipFile(archive) as z:
        rows = z.read("out/d4e1a3c8fb42-smoke-0ad885ffd4bb-b13701.jsonl").decode().split("\n")
    rows = [json.loads(x) for x in rows if x]
    assert len(rows) == 100 and run.phase0_differences(rows) == []
    assert run.phase0_differences(rows[1:]) == [rows[0]["id"]]


def test_dead_server_leaves_the_job_open_and_the_rest_runs(play, monkeypatch):
    real = run.Server

    def server(release, *args, command, **kw):
        if release.name == "bad-no-context":
            command = [sys.executable, "-c", "raise SystemExit(3)"]
        return real(release, *args, command=command, **kw)

    monkeypatch.setattr(run, "Server", server)
    _, progress = play(QA)
    assert progress["left"] == 1 and progress["done"] == 2 and progress["error"] is None


def test_a_transient_smoke_error_is_left_for_the_next_session(play, monkeypatch):
    real, seen = run.chat, []

    def chat(url, body, *timeout):
        seen.append(body)
        return {"output": "", "error": "timeout"} if len(seen) == 5 else real(url, body, *timeout)

    monkeypatch.setattr(run, "chat", chat)
    # not a difference from Phase 0: kaggle_run.py stops on an error but goes on after an open job
    _, progress = play([{"release": "releases/massive-json/stable.toml", "split": "smoke"}, *QA])
    assert progress["error"] is None and not progress["finished"] and progress["progressed"] and progress["done"] == 0


def test_a_failed_download_leaves_only_its_job_open(play):
    def fetch(model, models):
        if model["file"] == "Qwen3.5-0.8B-UD-Q2_K_XL.gguf":
            raise OSError("503")
        return fake_fetch(model, models)

    q2 = {"release": "releases/massive-json/bad-q2.toml", "split": "smoke"}
    _, progress = play([q2, *QA], fetch=fetch)
    assert progress["error"] is None and progress["left"] == 1 and progress["done"] == 3
