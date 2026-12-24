import hashlib
import json
import io
import sys
import threading
import time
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


def ask(content):
    return [{"role": "user", "content": content}]


def test_server_errors(tmp_path):
    config = phase0.config("m.gguf")
    server = phase0.Server(FAKE, "m.gguf", 0, tmp_path / "s.log", config["server"]).wait()
    try:
        row = phase0.chat(server, ask("chào"), config["request"])
        assert row == {"output": "CHÀO", "finish_reason": "stop", "latency_ms": 3.5, "completion_tokens": 3,
                       "cached_tokens": 7}
        with pytest.raises(phase0.Rejected, match="HTTP 400.*no schema"):
            phase0.chat(server, ask("bad"), config["request"])
        with pytest.raises(phase0.ServerDied):
            phase0.chat(server, ask("die"), config["request"])
    finally:
        server.stop()


def test_job_id_changes_with_anything_that_is_sent():
    name = "Qwen3.5-0.8B-Q8_0.gguf"
    prompts = {"1": ask("chào")}
    a = phase0.job_id(phase0.config(name), "smoke", prompts)
    assert a == phase0.job_id(phase0.config(name), "smoke", {"1": ask("chào")})
    assert a.endswith("-smoke-0ad885ffd4bb-b13701")
    others = [
        (phase0.config(name, max_tokens=16), prompts),
        (phase0.config(name, ctx=2048), prompts),
        (phase0.config(name, server=["--jinja"]), prompts),
        (phase0.config(name, temperature=1), prompts),
        (phase0.config(name, response_format={"type": "json_object"}), prompts),
        (phase0.config(name), {"1": ask("xin chào")}),
        (phase0.config(name), {"2": ask("chào")}),
    ]
    assert len({a, *(phase0.job_id(c, "smoke", p) for c, p in others)}) == 8


def test_two_workers_download_a_model_once(tmp_path, monkeypatch):
    opened = []

    def slow(url, timeout):
        opened.append(url)
        time.sleep(0.2)
        return io.BytesIO(b"model")

    monkeypatch.setattr(phase0.urllib.request, "urlopen", slow)
    monkeypatch.setitem(phase0.MODELS, "m.gguf", ("r", "c", hashlib.sha256(b"model").hexdigest()))
    got = []
    threads = [threading.Thread(target=lambda: got.append(phase0.get_model("m.gguf", tmp_path))) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(got) == 2 and len(opened) == 1 and got[0].read_bytes() == b"model"


def play(tmp_path, contents, expected=()):
    """One job on the fake server; returns the session, the rows and the number of server starts."""
    rows = [{"id": str(i), "input": c} for i, c in enumerate(contents)]
    config = phase0.config("m.gguf")
    s = session.Session(tmp_path, None, elapsed0=0)
    starts = []

    def work(server):
        starts.append(server)
        s.run_job("job", rows, lambda r: phase0.chat(server, ask(r["input"]), config["request"]), expected)

    s.run(lambda: phase0.on_both_gpus([lambda gpu: phase0.run_model(s, FAKE, "m.gguf", gpu, "m", config, work)]), 0.05)
    return s, s.rows("job"), len(starts)


def test_hung_server_is_restarted_after_three_timeouts(tmp_path, monkeypatch):
    monkeypatch.setattr(phase0, "CALL_TIMEOUT", 1)
    s, rows, starts = play(tmp_path, ["a", "hang", "b", "c", "d", "e"])
    # the fake server answers one call at a time, so b and c time out behind "hang"
    assert starts == 2 and s.error is None
    assert [r["id"] for r in rows if r.get("error")] == ["1", "2"]
    assert [r["output"] for r in rows if not r.get("error")] == ["A", "C", "D", "E"]


def test_second_death_stops_the_job_only(tmp_path):
    s, rows, starts = play(tmp_path, ["a", "die", "b"])
    assert starts == 2 and "ServerDied" in s.error and [r["output"] for r in rows] == ["A"]


def test_expected_failures_are_results_and_finish_the_job(tmp_path):
    s, rows, starts = play(tmp_path, ["bad", "a", "die", "b"], (phase0.Rejected, phase0.ServerDied))
    assert starts == 1 and s.error is None and s.is_done("job")
    assert "HTTP 400" in rows[0]["failed"] and rows[1]["output"] == "A"
    assert "ServerDied" in rows[2]["failed"] and "ServerDied" in rows[3]["failed"]


def test_unexpected_http_400_is_an_error_and_keeps_the_job_open(tmp_path):
    s, rows, _ = play(tmp_path, ["bad", "a"])
    assert "HTTP 400" in rows[0]["error"] and not s.is_done("job")


def test_dead_server_does_not_drop_the_queue():
    seen = []

    def dies(gpu):
        raise phase0.ServerDied("gone")

    with pytest.raises(phase0.ServerDied):
        phase0.on_both_gpus([dies, dies, *[seen.append] * 4])
    assert len(seen) == 4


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
