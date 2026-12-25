"""The Phase 9 experiment against the fake server. Its rows are replaced by a few from splits that are in the repo."""

import json
import os
import subprocess
import sys
import time
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path[:0] = [str(ROOT / "kaggle"), str(ROOT / "kaggle" / "src"), str(ROOT / "scripts"), str(ROOT)]

import build_notebooks  # noqa: E402
import kaggle_run  # noqa: E402
import phase0  # noqa: E402
import run  # noqa: E402
from experiments.gate import run as gate  # noqa: E402
from lrg.run.runner import load_split  # noqa: E402
from lrg.serve import controller  # noqa: E402

FAKE = [sys.executable, str(ROOT / "tests/fakes/llama.py")]
ENTRIES = {Path(e["release"]).stem if "experiments" in e["release"] else e["contract"]: e for e in gate.load_entries()}
# truth is not looked at, and the WikiLingua text is not in the repository
ROWS = {"offline": ("offline", 20), "truth": ("smoke", 10), "wikilingua300": ("xquad", 6), "wikilingua_truth": ("xquad600", 6)}


def rows(name, root):
    source, n = ROWS.get(name, (name, 100))
    return load_split(source, root)[:n]


def fake_fetch(model, models):
    models.mkdir(parents=True, exist_ok=True)
    (models / model["file"]).write_bytes(b"")


@pytest.fixture
def play(tmp_path, monkeypatch):
    monkeypatch.setattr("lrg.run.server.verified", lambda model, path: path)
    monkeypatch.setattr(run, "build_splits", lambda specs, root: None)  # it downloads
    monkeypatch.setattr(run, "load_split", rows)
    monkeypatch.setattr(gate, "load_split", rows)

    def go(names, work="w", previous=None, build="b1", canary=True, **kw):
        entries = [{**ENTRIES[n], "canary": canary and ENTRIES[n]["canary"]} for n in names]
        kw.setdefault("elapsed0", 0)
        # as on Kaggle, only the output of a session reaches the next one
        phase0.main(FAKE, {"build": build}, tmp_path / f"temp-{work}", tmp_path / work, previous,
                    pipeline=lambda *a: gate.pipeline(*a, entries=entries, fetch=fake_fetch), **kw)
        return tmp_path / work, json.loads((tmp_path / work / "progress.json").read_text("utf-8"))

    return go


def read(work, pattern):
    (path,) = (work / "out").glob(pattern)
    return [json.loads(line) for line in path.read_text("utf-8").split("\n") if line]


def test_job_list_is_the_protocol():
    entries = gate.load_entries()
    split = tomllib.loads((ROOT / "experiments/gate/split.toml").read_text("utf-8"))
    tune = {n for names in split["tune"].values() for n in names}
    assert len(entries) == 45 and len({e["release_id"] for e in entries}) == 45
    for e in entries:
        release = gate.load_release(ROOT / e["release"])
        assert (release.contract, gate.release_id(release, ROOT)) == (e["contract"], e["release_id"])
        assert e["gpu"] == (0 if e["contract"] in ("massive-json", "qa-short-v2") else 1)
        assert e["canary"] == (e["contract"].startswith("massive-") and release.name != "stable")
    assert {tuple(e["splits"]) for e in entries} == {
        ("offline", "truth"), ("xquad600", "xquad_truth"), ("wikilingua300", "wikilingua_truth"), ("bfcl300", "bfcl_truth"),
    }
    order = [e["contract"] for e in entries]
    for contract in set(order):  # stable right before the releases that are compared with it
        first = order.index(contract)
        assert entries[first]["release"] == gate.stable_path(contract)
        assert set(order[first : first + order.count(contract)]) == {contract}
    pilot = [Path(e["release"]).stem for e in gate.load_entries(pilot=True)]
    assert pilot == ["stable", "json-wrong-examples", "stable", "summary-q6"] and {pilot[1], pilot[3]} <= tune


def test_pilot_entries_end_to_end_then_a_session_that_skips_what_is_done(play, monkeypatch):
    pilot = [n for n, e in ENTRIES.items() if e["pilot"]]
    first, progress = play(pilot)
    assert progress["finished"] and progress["error"] is None and not progress["warnings"]
    assert progress["done"] == 4 * 2 + 1
    result, repeat = read(first, "canary-json-wrong-examples-*.jsonl")
    assert result["decision"] == "PROMOTE" and repeat == {"id": "repeat", "not_needed": True}
    assert [len(p) for p in result["probes"].values()] == [300, 300]
    lives = [e["data"] for e in result["events"] if e["kind"] == "live_check"]
    assert len(lives) == 3 and all(x["stable"] == x["canary"] == [0, 0] for x in lives)  # no traffic

    called = []
    real = run.chat
    monkeypatch.setattr(run, "chat", lambda url, body, *a: called.append(url) or real(url, body, *a))
    # Q2 is blocked by the offline gate, and goes into its canary all the same
    second, progress = play([*pilot, "massive-intent", "intent-q2"], "w2", first)
    assert progress["finished"] and progress["session"] == 2 and progress["streak"] == 2 and progress["done"] == 14
    assert len(called) == 2 * (20 + 10 + 2) and set(called) == {"http://127.0.0.1:8082"}  # nothing finished again
    with zipfile.ZipFile(second / "results.zip") as z:  # the tag, build and GPU of every session
        assert {"logs/env-1.json", "logs/env-2.json"} <= set(z.namelist())
        assert json.loads(z.read("logs/env-1.json")) == {"build": "b1"}
    for path in (first / "out").iterdir():
        assert (second / "out" / path.name).read_bytes() == path.read_bytes()
    row = read(second, f"{ENTRIES['intent-q2']['release_id']}-offline-*.jsonl")[0]
    assert (row["gpu"], row["session"]) == (1, 2)
    result = read(second, "canary-intent-q2-*.jsonl")[0]
    assert result["decision"] == "ROLLBACK"
    assert [e["data"]["verified"] for e in result["events"] if e["kind"] == "rollback_check"] == [True]
    with zipfile.ZipFile(second / "results.zip") as z:
        assert len([n for n in z.namelist() if n.startswith("out/canary-") and n.endswith(".done")]) == 2


def test_a_canary_cut_in_the_middle_starts_again_from_nothing(play, monkeypatch):
    names = ["massive-json", "json-10-examples"]
    late = [0]
    real = controller.Controller._probe

    def probe(self, rollout_id, look):
        if look == 2:
            late[0] = 11 * 3600 + 29 * 60  # past the watchdog, with look 1 answered
            time.sleep(3)  # the watchdog packs the results and stops both servers
            raise RuntimeError("the servers are gone")
        return real(self, rollout_id, look)

    monkeypatch.setattr(controller.Controller, "_probe", probe)
    first, progress = play(names, clock=lambda: time.monotonic() + late[0])
    assert progress["left"] == 1 and progress["done"] == 4 and progress["error"] is None
    assert not list((first / "out").glob("canary-*"))

    monkeypatch.setattr(controller.Controller, "_probe", real)
    second, progress = play(names, "w2", first)
    assert progress["finished"] and progress["done"] == 5
    result = read(second, "canary-json-10-examples-*.jsonl")[0]
    assert result["session"] == 2 and [e["data"]["n"] for e in result["events"] if e["kind"] == "look"] == [100, 200, 300]


def test_no_canary_starts_without_time_for_all_of_it(play, monkeypatch):
    monkeypatch.setattr(gate.local, "run", lambda *a, **kw: pytest.fail("started"))
    _, progress = play(["massive-json", "json-10-examples"], elapsed0=11 * 3600 + 20 * 60 - gate.CANARY_S + 1)
    assert progress["left"] == 1 and progress["done"] == 4 and progress["error"] is None


DIES = """
import os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        os._exit(3)

HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
"""


def break_server(monkeypatch, *names, code="raise SystemExit(3)"):
    real = run.Server

    def server(release, *args, command, **kw):
        if release.name in names:
            command = [sys.executable, "-c", code]
        return real(release, *args, command=command, **kw)

    monkeypatch.setattr(run, "Server", server)


@pytest.mark.parametrize("how", ["exits", "dies on the first request", "refuses requests"])
def test_a_refused_release_is_recorded_after_two_sessions(play, monkeypatch, how):
    names = ["massive-json", "json-alpaca-template"]
    if how == "exits":
        break_server(monkeypatch, "json-alpaca-template")
    elif how == "dies on the first request":
        break_server(monkeypatch, "json-alpaca-template", code=DIES)
    else:
        real_server, real_chat, broken = run.Server, run.chat, set()

        def server(release, port, **kw):
            (broken.add if release.server.get("chat_template") else broken.discard)(f"http://127.0.0.1:{port}")
            return real_server(release, port, **kw)

        monkeypatch.setattr(run, "Server", server)
        monkeypatch.setattr(run, "chat", lambda url, *a: {"output": "", "error": "HTTP 500: template"}
                            if url in broken else real_chat(url, *a))
    monkeypatch.setattr(gate.local, "run", lambda *a, **kw: pytest.fail("a canary of a release that does not start"))
    first, progress = play(names)
    assert progress["left"] == 3 and progress["done"] == 2 and progress["error"] is None and not progress["warnings"]
    second, progress = play(names, "w2", first)
    assert progress["finished"] and progress["progressed"]
    refused = read(second, f"{ENTRIES['json-alpaca-template']['release_id']}-offline-*.jsonl")
    assert len(refused) == 20 and all(r["error"] and r["not_runnable"] for r in refused)
    assert all(r["not_runnable"] for r in read(second, "canary-json-alpaca-template-*.jsonl"))


def test_a_broken_gpu_does_not_condemn_a_release(play, monkeypatch):
    names = ["massive-json", "json-alpaca-template"]
    first, _ = play(names[:1], canary=False)
    break_server(monkeypatch, "json-alpaca-template", "stable")
    for i in (2, 3):
        first, progress = play(names, f"w{i}", first, canary=False)
    assert progress["left"] == 2 and not (first / "out/refusals.json").exists()


def test_stable_is_run_once_more_when_the_gate_would_pause(play, monkeypatch):
    real, seen = run.chat, []

    def chat(url, body, *timeout):
        seen.append(body)
        # calls 2-21 are the first pass over the gate rows of stable, after its warm-up
        return {"output": "", "error": "rejected: HTTP 400: x"} if 2 <= len(seen) <= 4 else real(url, body, *timeout)

    monkeypatch.setattr(run, "chat", chat)
    work, progress = play(["massive-json"])
    assert progress["finished"] and progress["done"] == 3
    rid = ENTRIES["massive-json"]["release_id"]
    assert sum("error" in r for r in read(work, f"{rid}-offline-0*.jsonl")) == 3
    assert not any("error" in r for r in read(work, f"{rid}-offline-rerun-*.jsonl"))


def test_a_paused_canary_gets_one_repeat(play, monkeypatch):
    ran = []

    def local_run(contract, stable, release, probes, db, *, inputs, **kw):
        ran.append(inputs)
        gate.Store(db).close()
        return {"decision": "PAUSE", "rollout_id": 1}

    monkeypatch.setattr(gate.local, "run", local_run)
    work, progress = play(["massive-json", "json-10-examples"])
    assert progress["finished"] and ran == [(), ()]
    assert [r["decision"] for r in read(work, "canary-*.jsonl")] == ["PAUSE", "PAUSE"]


def test_another_release_id_than_the_registered_one_stops_everything(play, monkeypatch):
    monkeypatch.setitem(ENTRIES, "json-10-examples", {**ENTRIES["json-10-examples"], "release_id": "0" * 12})
    _, progress = play(["massive-json", "json-10-examples"])
    assert "as registered" in progress["error"] and progress["done"] == 0


def test_notebook_matches_sources_and_refuses_to_run_without_the_tag(tmp_path):
    built = build_notebooks.build_experiment()
    assert (ROOT / "kaggle/experiment.ipynb").read_text("utf-8") == built
    assert len(built.encode()) < build_notebooks.LIMIT
    cells = [c["source"] for c in json.loads(built)["cells"]]
    for source in cells:
        compile(source, "cell", "exec")
    path, names = list(sys.path), {}
    try:
        exec(cells[0].replace("'/kaggle/temp/lrg'", repr(str(tmp_path))), names)
        exec(cells[1], names)
        with pytest.raises(RuntimeError, match="protocol-v1"):
            exec(cells[2], names)
        exec(cells[2], {**names, "PROTOCOL": "a" * 40})
    finally:
        sys.path[:] = path
    gate.build_examples.ROOT, there = tmp_path, gate.build_examples.ROOT
    try:  # the pools are not in the notebook: it builds them, and gets the registered ids
        (tmp_path / "data/splits/examples.jsonl").write_bytes((ROOT / "data/splits/examples.jsonl").read_bytes())
        gate.build_examples.main()
    finally:
        gate.build_examples.ROOT = there
    for e in gate.load_entries(tmp_path):
        assert gate.release_id(gate.load_release(tmp_path / e["release"]), tmp_path) == e["release_id"]


def test_an_installed_package_named_experiments_does_not_shadow_ours(tmp_path):
    other = tmp_path / "site/experiments"
    other.mkdir(parents=True)
    (other / "__init__.py").write_text("raise ImportError('the wrong one')")
    cells = [c["source"] for c in json.loads(build_notebooks.build_experiment())["cells"]]
    unpack = cells[0].replace("'/kaggle/temp/lrg'", repr(str(tmp_path / "lrg")))
    setting = "PROTOCOL = 'a' * 40"
    script = tmp_path / "cells.py"
    end = "import experiments.gate.run as r\nprint(r.__file__)"
    script.write_text("\n".join([unpack, setting, cells[2], end]), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(tmp_path / "site")}
    done = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True)
    assert Path(done.stdout.strip()) == tmp_path / "lrg/experiments/gate/run.py", done.stderr


def test_main_records_the_tag_and_ends_before_the_quota(monkeypatch):
    got = {}
    monkeypatch.setattr(phase0, "environment", lambda devices, build: {"build": build})
    monkeypatch.setattr(phase0, "previous_output", lambda: None)
    monkeypatch.setattr(gate, "session_age", lambda: 100)
    monkeypatch.setattr(phase0, "main", lambda command, env, **kw: got.update(kw, env=env))
    gate.main(FAKE, "", "b1", "a" * 40, True, 5.0)
    assert got["env"] == {"build": "b1-pilot", "protocol_v1": "a" * 40, "pilot": True}
    assert got["elapsed0"] == 100 + 7 * 3600  # 11:30 is reached after 4.5 hours
    assert gate.quota_gap(30.0) == 0


def test_forecast_uses_what_was_measured(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "load_split", lambda name, root: [0] * {"offline": 600, "truth": 1000, "xquad600": 600,
        "xquad_truth": 481, "wikilingua300": 300, "wikilingua_truth": 1000, "bfcl300": 300, "bfcl_truth": 284}[name])
    archive = tmp_path / "results.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("out/x.jsonl", "")
    planned = gate.forecast(archive)
    assert planned["total"] == pytest.approx(9.1, abs=0.15)  # protocol.md, which rounds up
    look1 = {"id": "canary", "seconds": 150, "probes": {"stable": [0] * 300, "canary": [0] * 300}}
    others = [{"id": "repeat", "not_needed": True}, {**look1, "seconds": 9, "probes": {"stable": [], "canary": []}}]
    lines = "\n".join(map(json.dumps, [look1, *others]))
    row = {"id": "1", "release_id": ENTRIES["summary-q6"]["release_id"], "latency_ms": 1784}
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("out/x.jsonl", json.dumps(row) + "\n" + lines + "\n")
    slower = gate.forecast(archive)
    assert slower["gpu1"] == pytest.approx(planned["gpu1"] + 5200 * 0.892 / 3600)
    assert slower["canaries"] == pytest.approx(30 * 450 / 3600)  # stopped at look 1: a third of the work


def test_everything_fits_in_the_output_limit_of_kaggle():
    # 500 files is the limit remembered from Kaggle's documentation, not checked
    entries = gate.load_entries()
    canaries = sum(e["canary"] for e in entries)
    assert 2 * len(entries) * 3 + canaries * 3 + 5 * 3 + 2 + 4 < 500


def test_kaggle_run_fills_in_the_settings_cell(monkeypatch, tmp_path):
    seen = {}

    def must(*args):
        if args[0] == "quota":
            return "GPU,1h,9.50h,30.00h,2026-12-26T00:00:00"
        seen["book"] = json.loads((Path(args[3]) / "experiment.ipynb").read_text("utf-8"))
        return "Kernel version 1 successfully pushed."

    monkeypatch.setattr(kaggle_run, "must", must)
    quota = kaggle_run.check_quota(kaggle_run.MIN_QUOTA["experiment"])
    kaggle_run.push("experiment", "a", "me", None, ("a" * 40, True, quota))
    cell = seen["book"]["cells"][1]["source"]
    names = {}
    exec(cell, names)
    assert (names["PROTOCOL"], names["PILOT"], names["QUOTA_H"]) == ("a" * 40, True, 9.5)
