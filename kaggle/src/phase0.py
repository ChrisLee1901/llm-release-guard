"""Phase 0 on Kaggle T4 x2: tools, models, servers and the job loop. The experiment itself is in experiment.py."""

import hashlib
import http.client
import json
import os
import re
import subprocess
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from session import Session, Stop, session_age

LLAMA = "b13701"
RELEASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA}/"
# Digests from the GitHub release API, read 2026-12-25.
ARCHIVES = {
    f"llama-{LLAMA}-bin-ubuntu-cuda-12.8-x64.tar.gz": "d97c1641d201999357c1c5d316c02b1bdd193f84b21af7bd9943c45269f4b147",
    f"cudart-llama-{LLAMA}-bin-ubuntu-cuda-12.8-x64.tar.gz": "b1fe38ff6f8f59f4a833fd5d5583e1f7f3d45651ffe9ac5f4b86db4e730b5e70",
}
# file -> (repo, commit, sha256), from the Hugging Face tree API, read 2026-12-25.
Q35_08 = ("unsloth/Qwen3.5-0.8B-GGUF", "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0")
Q35_2 = ("unsloth/Qwen3.5-2B-GGUF", "f6d5376be1edb4d416d56da11e5397a961aca8ae")
Q3_17 = ("unsloth/Qwen3-1.7B-GGUF", "d7f544eead698dbd1f15126ef60b45a1e1933222")
MODELS = {
    "Qwen3.5-0.8B-Q8_0.gguf": (*Q35_08, "0ad885ffd4bb022fc4f0d33a3308fa108ef8613159d3b3a67e23abca056b7a6c"),
    "Qwen3.5-0.8B-UD-Q2_K_XL.gguf": (*Q35_08, "8d992fef3b0bd269eb4ef2ed492b2b02f9027a055d6a764b700f4092593c9909"),
    "Qwen3.5-0.8B-UD-Q8_K_XL.gguf": (*Q35_08, "167183aecc0735359970e977c21a88c7d69112be06aa5d2df27c0d2a23662805"),
    "Qwen3.5-2B-Q4_K_M.gguf": (*Q35_2, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"),
    "Qwen3.5-2B-UD-Q2_K_XL.gguf": (*Q35_2, "dbcf28421dece9c86884f9da5a2291c8214be7920623f1fcb663ed8f58b38ccb"),
    "Qwen3.5-2B-UD-Q6_K_XL.gguf": (*Q35_2, "2f956e57c27b3f257916825d9d3bc174269f3df9c6fcf87a64da666c0e7a518a"),
    "Qwen3-1.7B-Q4_K_M.gguf": (*Q3_17, "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897"),
    "Qwen3-1.7B-UD-Q2_K_XL.gguf": (*Q3_17, "4a76542930ebab924832e9fe5d1970122564c026411162ee48a4d503b1a16f5f"),
    "Qwen3-1.7B-UD-Q6_K_XL.gguf": (*Q3_17, "9e7232c93d12498a74a19826c367681314d86d5e468dacc6afe24bc6adbd7754"),
}
SERVER_ARGS = ["--fit", "off", "-ngl", "99", "--parallel", "1", "--cache-ram", "256"]
CALL_TIMEOUT = 120
MAX_TIMEOUTS = 3  # in a row: the server is hung
SAMPLING = {"temperature": 0, "presence_penalty": 0, "seed": 0}
DATA = Path(__file__).resolve().parents[1] / "data"  # same layout here and on Kaggle


# --- tools and models
def download(url, dest, sha256, tries=3):
    """Download to dest unless it is already there; the hash must match either way."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(tries):
        if not dest.exists():
            try:
                with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                part.replace(dest)
            except OSError:
                if attempt == tries - 1:
                    raise
                time.sleep(5 * attempt)
                continue
        with dest.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        if digest == sha256:
            return dest
        dest.unlink()
    raise RuntimeError(f"SHA-256 mismatch for {url}: {digest}")


def install(temp):
    """llama.cpp under temp; returns the llama-server command."""
    for name, sha256 in ARCHIVES.items():
        with tarfile.open(download(RELEASE + name, temp / name, sha256)) as tar:
            tar.extractall(temp / "llama", filter="data")
    return [str(next((temp / "llama").rglob("llama-server")))]


DOWNLOAD_LOCK = threading.Lock()  # both GPU workers may want the same file


def get_model(name, temp):
    repo, commit, sha256 = MODELS[name]
    with DOWNLOAD_LOCK:
        return download(f"https://huggingface.co/{repo}/resolve/{commit}/{name}", temp / "models" / name, sha256)


def server_env(command, gpu=None):
    """The CUDA runtime from the archive, plus Kaggle's own path, which holds the driver's libcuda."""
    libs = sorted(str(p) for p in Path(command[0]).parent.parent.glob("*llama-*"))
    env = {**os.environ, "LD_LIBRARY_PATH": ":".join([*libs, os.environ.get("LD_LIBRARY_PATH", "")])}
    env["CUDA_CACHE_MAXSIZE"] = str(4 << 30)  # keep the kernels compiled for the T4, see Server.wait
    if gpu is not None:
        env["CUDA_VISIBLE_DEVICES"] = str(gpu)
        env["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"  # same numbers as nvidia-smi
    return env


def check_gpus(command):
    """Stop at once when llama.cpp does not see both GPUs: it would run on CPU without an error."""
    out = subprocess.run([*command, "--list-devices"], env=server_env(command), capture_output=True, text=True, timeout=120)
    print(out.stdout)
    n = len(re.findall(r"^\s*CUDA\d+:", out.stdout, re.M))
    if n < 2:
        raise RuntimeError(f"DỪNG: llama-server chỉ thấy {n}/2 GPU. Chọn accelerator NvidiaTeslaT4.\n{out.stdout}{out.stderr}")
    return out.stdout


# --- server
class ServerDied(RuntimeError):
    """The server exited, or hung and was stopped. mid_run: it had started and answered the warm-up."""

    def __init__(self, message, mid_run=False):
        super().__init__(message)
        self.mid_run = mid_run


class Rejected(ValueError):
    """The server does not accept this request (HTTP 400), or cannot parse what the model wrote for it."""


def config(model, *, ctx=4096, server=(), max_tokens=256, **request):
    """Everything that decides the output, apart from the prompts. job_id hashes it."""
    request = {"max_tokens": max_tokens, **SAMPLING, "chat_template_kwargs": {"enable_thinking": False}, **request}
    return {"model": model, "server": [*SERVER_ARGS, "-c", str(ctx), *server], "request": request}


class Server:
    def __init__(self, command, model, gpu, log, args):
        self.url = f"http://127.0.0.1:{8081 + gpu}"
        self.log = log.open("ab")
        self.timeouts = 0
        args = ["-m", str(model), "--host", "127.0.0.1", "--port", str(8081 + gpu), *args]
        self.process = subprocess.Popen([*command, *args], env=server_env(command, gpu), stdout=self.log, stderr=self.log)

    def wait(self, timeout=300):
        """Wait until ready, then warm up: on a T4 the first use compiles the CUDA kernels (up to 4.5 minutes)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                break
            try:
                urllib.request.urlopen(self.url + "/health", timeout=2).close()
            except OSError:  # not listening yet, or 503 while the model loads
                time.sleep(0.3)
                continue
            body = {"messages": [{"role": "user", "content": "một hai ba " * 300}], "max_tokens": 16}
            try:
                self.post("/v1/chat/completions", body, timeout=600)
            except (OSError, ValueError, ServerDied) as e:
                self.stop()
                raise ServerDied(f"{self.url} failed in the warm-up: {e}") from None
            return self
        self.stop()
        raise ServerDied(f"{self.url} did not come up, see {self.log.name}")

    def post(self, path, body, timeout=None):
        data = json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout or CALL_TIMEOUT) as r:
                reply = json.load(r)
            self.timeouts = 0
            return reply
        except urllib.error.HTTPError as e:
            self.timeouts = 0
            text = e.read(2000).decode(errors="replace")
            # HTTP 500 with this text (common/chat.cpp) is about the model's output, not about the server
            final = e.code == 400 or "output that does not match the expected" in text
            raise (Rejected if final else ValueError)(f"HTTP {e.code}: {text}") from None
        except (OSError, http.client.HTTPException) as e:
            if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
                self.timeouts += 1
                if self.timeouts < MAX_TIMEOUTS:
                    raise
                self.stop()
                raise ServerDied(f"{self.url} hung: {MAX_TIMEOUTS} timeouts in a row, see {self.log.name}", True) from None
            try:
                code = self.process.wait(2)  # after a crash the connection drops before the exit code is there
            except subprocess.TimeoutExpired:
                raise OSError(repr(e)) from None
            raise ServerDied(f"{self.url} exited with {code}, see {self.log.name}", True) from None

    def stop(self):
        self.process.terminate()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(10)
        self.log.close()


def chat(server, messages, request):
    """One chat call with config()["request"] -> the fields of a result row."""
    reply = server.post("/v1/chat/completions", {"messages": messages, **request})
    choice, timings = reply["choices"][0], reply.get("timings") or {}
    latency = timings["prompt_ms"] + timings["predicted_ms"] if timings else None
    return {
        "output": choice["message"]["content"],
        "finish_reason": choice["finish_reason"],
        "latency_ms": latency,
        "completion_tokens": reply["usage"]["completion_tokens"],
        "cached_tokens": timings.get("cache_n"),
    }


def complete(server, prompt, request):
    """One /completion call on a ready-made prompt, same fields as chat()."""
    reply = server.post("/completion", {"prompt": prompt, **request})
    timings = reply["timings"]
    return {
        "output": reply["content"],
        "finish_reason": "length" if reply["stop_type"] == "limit" else "stop",
        "latency_ms": timings["prompt_ms"] + timings["predicted_ms"],
        "completion_tokens": reply["tokens_predicted"],
        "cached_tokens": timings.get("cache_n"),
    }


def gpu_memory(gpu):
    """MiB in use. llama-server reserves its buffers when it loads, so after the warm-up this is the peak."""
    try:
        out = subprocess.run(["nvidia-smi", "-i", str(gpu), "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, check=True, timeout=30)
        return int(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


# --- jobs
def job_id(config, part, prompts):
    """prompts: row id -> what is sent for it (messages, or a raw prompt), so new wording is a new job."""
    content = json.dumps([config, prompts], sort_keys=True, ensure_ascii=False)
    release = hashlib.sha256(content.encode()).hexdigest()[:12]
    return f"{release}-{part}-{MODELS[config['model']][2][:12]}-{LLAMA}"


def load(part, folder=DATA):
    return [json.loads(line) for line in (folder / f"{part}.jsonl").read_text(encoding="utf-8").splitlines()]


def on_both_gpus(jobs):
    """Each GPU takes the next job(gpu) from one queue. An error stops both, but a dead server only ends its own job."""
    queue, errors, died, lock = list(jobs), [], [], threading.Lock()

    def worker(gpu):
        while True:
            with lock:
                if not queue or errors:
                    return
                job = queue.pop(0)
            try:
                job(gpu)
            except ServerDied as e:
                died.append(e)
            except BaseException as e:
                errors.append(e)

    threads = [threading.Thread(target=worker, args=(gpu,), daemon=True) for gpu in (0, 1)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise next((e for e in errors if not isinstance(e, Stop)), errors[0])
    if died:
        raise died[0]


def run_model(session, command, model, gpu, name, config, work):
    """Start a server, run work(server), stop it. work must be resumable: if the server dies, both run once more.

    To record a server that never starts as a result, catch ServerDied around this call and raise it again in
    session.run_job(..., expected=(ServerDied,)). run_job refuses to record one with mid_run.
    """
    try:
        return _run_model(session, command, model, gpu, name, config, work)
    except ServerDied as e:
        print(f"{name}: {e}; starting it again", flush=True)
        return _run_model(session, command, model, gpu, name, config, work)


def _run_model(session, command, model, gpu, name, config, work):
    # shortcut: fixed 900 s guess for start and warm-up (measured up to 262 s), use real timings if sessions get tight
    if not session.can_start(900):
        raise Stop
    server = Server(command, model, gpu, session.logs / f"{name}.log", config["server"])
    session.add_server(server)
    try:
        server.wait()
        return work(server)
    finally:
        server.stop()


# --- notebook entry points
def previous_output(root=Path("/kaggle/input")):
    """The mounted output of the previous session: the one with the highest session number."""
    found = [(json.loads(p.read_text(encoding="utf-8"))["session"], p.parent) for p in root.rglob("progress.json")]
    return max(found)[1] if found else None


def environment(devices, build):
    gpus = subprocess.run(["nvidia-smi", "--query-gpu=index,name,driver_version,memory.total", "--format=csv,noheader"],
                          capture_output=True, text=True, check=True).stdout.splitlines()
    return {"gpus": gpus, "devices": devices, "llama_cpp": LLAMA, "build": build, "archives": ARCHIVES,
            "models": {k: dict(zip(("repo", "commit", "sha256"), v, strict=True)) for k, v in MODELS.items()}}


def main(command, env, temp=Path("/kaggle/temp"), work=Path("/kaggle/working"), previous=None, *, pipeline, **kw):
    kw.setdefault("elapsed0", session_age())
    session = Session(work, previous, build=env["build"], **kw)
    (work / "env.json").write_text(json.dumps(env, ensure_ascii=False, indent=1), encoding="utf-8")
    session.run(lambda: pipeline(session, command, temp))


def message(work=Path("/kaggle/working")):
    p = json.loads((work / "progress.json").read_text(encoding="utf-8"))
    lines = [*p["warnings"], *([p["error"]] if p["error"] else [])]
    return "\n".join([*lines, "XONG TẤT CẢ" if p["finished"] else f"CÒN {p['left']} VIỆC"])
