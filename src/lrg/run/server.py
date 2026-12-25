"""Start and stop llama-server for a release. The model file must match its hash first."""

import hashlib
import os
import subprocess
import time
import urllib.request
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from lrg.core.config import ConfigError
from lrg.core.types import Release
from lrg.run.client import WARM_UP, chat

COMMAND = [os.environ.get("LLAMA_SERVER", "llama-server")]
MODELS = Path(os.environ.get("LRG_MODELS", "models"))
FLAGS = ["--fit", "off", "-ngl", "99", "--parallel", "1", "--cache-ram", "256"]


class ModelError(ValueError):
    pass


class ServerDied(RuntimeError):
    pass


def model_path(model: Mapping, models: Path) -> Path:
    name = model["file"]
    if Path(name).name != name or not isinstance(model.get("sha256"), str):
        raise ModelError(f"model cần tên file không kèm thư mục và sha256: {name}")
    return models / name


def verified(model: Mapping, path: Path) -> Path:
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != model["sha256"]:
        raise ModelError(f"SHA-256 không khớp: {path.name} là {digest}, cần {model['sha256']}")
    return path


def server_args(release: Release, model: Path, port: int) -> list[str]:
    options = release.server
    if unknown := sorted(set(options) - {"ctx", "chat_template"}):
        raise ConfigError(f"khoá lạ trong server: {', '.join(unknown)}")
    if not isinstance(options.get("ctx"), int):
        raise ConfigError("server.ctx phải là số nguyên")
    args = ["-m", str(model), "--host", "127.0.0.1", "--port", str(port), *FLAGS, "-c", str(options["ctx"])]
    if "chat_template" in options:
        args += ["--jinja", "--chat-template", options["chat_template"]]
    return args


def warm_up(url: str) -> None:
    """One long call, so that every CUDA kernel is compiled before the first one that counts."""
    chat(url, {"messages": [{"role": "user", "content": "một hai ba " * 300}], "max_tokens": 16}, WARM_UP)


class Server:
    def __init__(
        self,
        release: Release,
        port: int,
        *,
        command: Sequence[str] | None = None,
        models: Path | None = None,
        env: Mapping[str, str] | None = None,
        log: Path | None = None,
    ):
        path = model_path(release.model, models or MODELS)
        if not path.is_file():
            raise ModelError(f"chưa có {path}, chạy scripts/fetch_model.py trước")
        args = [*(command or COMMAND), *server_args(release, verified(release.model, path), port)]
        self.url = f"http://127.0.0.1:{port}"
        self.log = log.open("ab") if log else subprocess.DEVNULL
        self.process = subprocess.Popen(args, env=env, stdout=self.log, stderr=self.log)

    def alive(self) -> bool:
        try:  # after a crash the connection drops before the exit code is there
            self.process.wait(2)
        except subprocess.TimeoutExpired:
            return True
        return False

    def wait(self, timeout: float = 300) -> "Server":
        """Wait until ready, then one long call so that every CUDA kernel is compiled, as in Phase 0."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self.process.poll() is None:
            try:
                urllib.request.urlopen(self.url + "/health", timeout=2).close()
            except OSError:  # not listening yet, or 503 while the model loads
                time.sleep(0.3)
                continue
            warm_up(self.url)
            return self
        raise ServerDied(f"{self.url} không lên, mã thoát {self.process.poll()}")

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(10)
        if not isinstance(self.log, int):
            self.log.close()


@contextmanager
def llama_server(release: Release, port: int, **options) -> Iterator[str]:
    server = Server(release, port, **options)
    try:
        yield server.wait().url
    finally:
        server.stop()
