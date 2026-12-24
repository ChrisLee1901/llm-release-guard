import hashlib
import json
import sys
import urllib.request
from dataclasses import replace
from pathlib import Path

import fetch_model
import pytest

from lrg import cli
from lrg.core.config import load_release
from lrg.run import server
from lrg.run.server import ModelError, ServerDied, llama_server, server_args

ROOT = Path(__file__).parents[2]
FAKE = [sys.executable, str(ROOT / "tests/fakes/llama.py")]
STABLE = load_release(ROOT / "releases/massive-json/stable.toml")


@pytest.fixture
def release(tmp_path):
    (tmp_path / "m.gguf").write_bytes(b"model")
    return replace(STABLE, model={"repo": "r", "file": "m.gguf", "sha256": hashlib.sha256(b"model").hexdigest()})


def test_required_flags():
    args = server_args(STABLE, Path("m.gguf"), 8082)
    text = " ".join(args)
    for flag in ("--fit off", "-ngl 99", "--parallel 1", "--cache-ram 256", "--host 127.0.0.1", "-c 4096"):
        assert flag in text
    assert "--chat-template" not in args
    wrong = load_release(ROOT / "releases/massive-json/bad-wrong-template.toml")
    assert server_args(wrong, Path("m"), 1)[-3:] == ["--jinja", "--chat-template", wrong.server["chat_template"]]
    with pytest.raises(ValueError, match="ctx"):
        server_args(replace(STABLE, server={}), Path("m"), 1)


def test_server_starts_and_stops(release, tmp_path):
    with llama_server(release, 18081, command=FAKE, models=tmp_path) as url:
        assert json.load(urllib.request.urlopen(url + "/health"))["status"] == "ok"
    with pytest.raises(OSError):
        urllib.request.urlopen(url + "/health", timeout=2)


def test_wrong_or_missing_model_is_refused_before_anything_starts(release, tmp_path, monkeypatch):
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: pytest.fail("started"))
    for change in ({"sha256": "0" * 64}, {"file": "none.gguf"}, {"file": "../m.gguf"}, {"sha256": None}):
        bad = replace(release, model={**release.model, **change})
        with pytest.raises(ModelError), llama_server(bad, 18081, command=FAKE, models=tmp_path):
            pass


def test_a_server_that_exits_is_reported(release, tmp_path):
    command = [sys.executable, "-c", "raise SystemExit(3)"]
    with pytest.raises(ServerDied), llama_server(release, 18081, command=command, models=tmp_path):
        pass


def test_fetch_renames_only_after_the_hash_matches(tmp_path, monkeypatch):
    source = tmp_path / "source.bin"
    source.write_bytes(b"model")
    monkeypatch.setattr(fetch_model, "url", lambda model: source.as_uri())
    monkeypatch.setattr(fetch_model.time, "sleep", lambda s: None)
    model = {"repo": "r", "file": "m.gguf", "sha256": hashlib.sha256(b"model").hexdigest()}
    path = fetch_model.fetch(model, tmp_path / "models")
    assert path.read_bytes() == b"model"
    source.unlink()
    assert fetch_model.fetch(model, tmp_path / "models") == path  # no second download
    source.write_bytes(b"tampered")
    with pytest.raises(ModelError, match="SHA-256"):
        fetch_model.fetch({**model, "file": "x.gguf"}, tmp_path / "models")
    assert [p.name for p in (tmp_path / "models").iterdir()] == ["m.gguf"]


def test_lrg_run_command(tmp_path, monkeypatch, capsys):
    (tmp_path / "models").mkdir()
    (tmp_path / "models/m.gguf").write_bytes(b"model")
    text = (ROOT / "releases/qa-short/stable.toml").read_text(encoding="utf-8")
    text = text.replace(STABLE.model["file"], "m.gguf")
    text = text.replace(STABLE.model["sha256"], hashlib.sha256(b"model").hexdigest())
    (tmp_path / "r.toml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(server, "COMMAND", FAKE)
    monkeypatch.setattr(server, "MODELS", tmp_path / "models")
    monkeypatch.chdir(ROOT)
    out = tmp_path / "out" / "a.jsonl"
    with pytest.raises(SystemExit) as e:
        cli.main(["run", "--release", str(tmp_path / "r.toml"), "--split", "xquad", "--out", str(out)])
    assert e.value.code == 0 and "100" in capsys.readouterr().out
    assert len(out.read_text(encoding="utf-8").splitlines()) == 100
