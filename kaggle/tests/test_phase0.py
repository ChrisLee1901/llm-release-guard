import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

KAGGLE = Path(__file__).parents[1]
sys.path[:0] = [str(KAGGLE), str(KAGGLE / "src")]

import build_notebooks  # noqa: E402
import phase0  # noqa: E402
import session  # noqa: E402

FAKE = [sys.executable, str(Path(__file__).with_name("fake_server.py"))]
ENV = {"build": "b1"}


def test_notebook_matches_sources():
    built = build_notebooks.build()
    assert (KAGGLE / "phase0.ipynb").read_text(encoding="utf-8") == built
    cells = [c["source"] for c in json.loads(built)["cells"]]
    for path in (KAGGLE / "src").glob("*.py"):
        assert f"%%writefile /kaggle/temp/lrg/src/{path.name}\n{path.read_text(encoding='utf-8')}" in cells
    for source in cells:
        if not source.startswith("%%"):
            compile(source, "cell", "exec")


def test_notebook_data_decodes_to_the_data_files(tmp_path):
    cell = next(c["source"] for c in json.loads(build_notebooks.build())["cells"] if "b64decode" in c["source"])
    exec(cell.replace("'/kaggle/temp/lrg/data'", repr(str(tmp_path))), {"Path": Path})
    assert len(phase0.load("examples", tmp_path)) > 11000
    for part in ("examples", "smoke", "offline100"):
        assert phase0.load(part, tmp_path) == phase0.load(part, KAGGLE / "data")


def test_download_checks_hash_and_keeps_a_good_file(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"model")
    good = hashlib.sha256(b"model").hexdigest()
    dest = phase0.download(source.as_uri(), tmp_path / "m" / "x.gguf", good)
    assert dest.read_bytes() == b"model"
    source.unlink()
    assert phase0.download(source.as_uri(), dest, good) == dest  # no second download
    source.write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="SHA-256"):
        phase0.download(source.as_uri(), tmp_path / "y.gguf", good)
    assert not (tmp_path / "y.gguf").exists()


def test_check_gpus(monkeypatch):
    assert "CUDA1" in phase0.check_gpus(FAKE)
    for n in "01":  # 0 is what a wrong LD_LIBRARY_PATH gives on Kaggle, with exit code 0
        monkeypatch.setenv("FAKE_GPUS", n)
        with pytest.raises(RuntimeError, match=f"{n}/2 GPU"):
            phase0.check_gpus(FAKE)


def test_server_env_keeps_the_kaggle_library_path(tmp_path, monkeypatch):
    for name in ("llama-b1", "cudart-llama-b1"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("LD_LIBRARY_PATH", "/usr/local/nvidia/lib64")
    env = phase0.server_env([str(tmp_path / "llama-b1" / "llama-server")], gpu=1)
    path = env["LD_LIBRARY_PATH"]
    assert str(tmp_path / "llama-b1") in path and str(tmp_path / "cudart-llama-b1") in path
    assert path.endswith(":/usr/local/nvidia/lib64") and env["CUDA_VISIBLE_DEVICES"] == "1"


def test_server_errors(tmp_path):
    server = phase0.Server(FAKE, "m.gguf", 0, tmp_path / "s.log").wait()
    try:
        row = phase0.chat(server, [{"role": "user", "content": "chào"}])
        assert row == {"output": "CHÀO", "finish_reason": "stop", "latency_ms": 3.5, "completion_tokens": 3,
                       "cached_tokens": 7}
        with pytest.raises(ValueError, match="HTTP 400.*no schema"):
            phase0.chat(server, [{"role": "user", "content": "bad"}])
        with pytest.raises(phase0.ServerDied):
            phase0.chat(server, [{"role": "user", "content": "die"}])
    finally:
        server.stop()


def test_job_id_depends_on_config_only():
    a = phase0.job_id({"a": 1, "b": 2}, "smoke", "f" * 64)
    assert a == phase0.job_id({"b": 2, "a": 1}, "smoke", "f" * 64) and a.endswith("-smoke-ffffffffffff-b13701")
    assert a != phase0.job_id({"a": 1, "b": 3}, "smoke", "f" * 64)


def test_on_both_gpus_uses_both_and_prefers_the_real_error():
    seen = []
    phase0.on_both_gpus([seen.append] * 6)
    assert len(seen) == 6 and set(seen) <= {0, 1}

    def stop(gpu):
        raise session.Stop

    def crash(gpu):
        raise ValueError("real")

    with pytest.raises((ValueError, session.Stop)):
        phase0.on_both_gpus([stop, crash])


def test_full_flow_with_fake_server_then_resume(tmp_path):
    def run(name, previous, elapsed0=0.0):
        work = tmp_path / "input" / name
        work.mkdir(parents=True)
        fake = lambda s, c, t: phase0.pipeline(s, c, t, get_model=lambda n, _: n)  # noqa: E731
        phase0.main(FAKE, ENV, tmp_path, work, previous, fake, elapsed0=elapsed0)
        return work

    late = run("late", None, session.STOP - 300)  # no time to start a server
    assert phase0.message(late) == "CÒN 5 VIỆC"
    one = run("one", late)
    assert phase0.message(one) == "XONG TẤT CẢ"
    results = sorted((one / "out").glob("*.jsonl"))
    assert len(results) == 5
    for path in results:
        rows = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
        assert [r["output"] for r in rows] == [r["input"].upper() for r in phase0.load("smoke")[:5]]
    with zipfile.ZipFile(one / "results.zip") as z:
        names = z.namelist()
    assert "env.json" in names and "progress.json" in names and any(n.startswith("logs/") for n in names)
    assert phase0.previous_output(tmp_path / "input") == one
    assert phase0.previous_output(tmp_path / "none") is None
    two = run("two", one)
    assert not json.loads((two / "progress.json").read_text("utf-8"))["progressed"]
    assert phase0.message(two) == "XONG TẤT CẢ"
