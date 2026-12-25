"""One canary without Docker: two llama-servers, the gateway, the controller and simulated users, all local.

Stable runs on GPU 0 and the canary on GPU 1, so their latencies can be compared.
"""

import asyncio
import http.client
import itertools
import json
import os
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

import uvicorn

from lrg.core.config import release_id
from lrg.core.types import Contract, Release
from lrg.run.client import TIMEOUT
from lrg.run.server import Server
from lrg.serve.controller import Controller
from lrg.serve.gateway import create_app
from lrg.serve.store import Store


def gpu_env(gpu: int) -> dict[str, str]:
    return {**os.environ, "CUDA_VISIBLE_DEVICES": str(gpu), "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}


@contextmanager
def _gateway(db: Path, backends: Mapping[str, tuple[Release, str]], root: Path) -> Iterator[str]:
    """The gateway under uvicorn on a free port, in its own thread; its Store is made on that thread."""
    box: dict = {}

    def serve() -> None:
        try:
            store = Store(db)
            try:
                app = create_app(store, backends, root=root)
                config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", access_log=False)
                box["server"] = uvicorn.Server(config)
                asyncio.run(box["server"].serve())
            finally:
                store.close()
        except BaseException as e:  # raised again on the caller's thread
            box["error"] = e

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        while thread.is_alive() and not ("server" in box and box["server"].started):
            time.sleep(0.05)
        if not thread.is_alive():
            raise RuntimeError("the gateway did not start") from box.get("error")
        yield f"http://127.0.0.1:{box['server'].servers[0].sockets[0].getsockname()[1]}"
    finally:
        if "server" in box:
            box["server"].should_exit = True
        thread.join()


@contextmanager
def _traffic(url: str, inputs: Sequence[str]) -> Iterator[dict[str, int]]:
    """Simulated traffic, closed loop: one virtual user, a new X-User-Id each time, the next question only after
    the answer. A fixed rate would queue up behind the slower release and turn that into its errors."""
    count, done = {"sent": 0, "failed": 0}, threading.Event()

    def user() -> None:
        for n, text in enumerate(itertools.cycle(inputs)):
            if done.is_set():
                return
            body = json.dumps({"messages": [{"role": "user", "content": text}]}).encode()
            headers = {"Content-Type": "application/json", "X-User-Id": f"simulated-{n}"}
            request = urllib.request.Request(url + "/v1/chat/completions", body, headers)
            count["sent"] += 1
            try:
                with urllib.request.urlopen(request, timeout=2 * TIMEOUT) as reply:  # canary, then stable
                    reply.read()
            except (OSError, http.client.HTTPException):
                count["failed"] += 1
                done.wait(0.1)

    thread = threading.Thread(target=user, daemon=True)
    thread.start()
    try:
        yield count
    finally:
        done.set()
        thread.join()


def run(
    contract: Contract,
    stable: Release,
    canary: Release,
    probes: Sequence[Sequence[dict]],
    db: Path,
    *,
    inputs: Sequence[str],
    root: Path = Path(),
    command: Sequence[str] | None = None,
    models: Path | None = None,
    envs: Sequence[Mapping[str, str]] | None = None,
    logs: Sequence[Path] | None = None,
    on_server: Callable[[Server], object] = lambda server: None,
) -> dict:
    """One rollout from start to decision; everything it started is stopped on the way out.

    db must not exist yet: a canary that was cut short starts again from nothing. inputs: the simulated questions;
    empty means no traffic.
    """
    if db.exists():
        raise ValueError(f"{db} already exists")
    envs = envs or (gpu_env(0), gpu_env(1))
    servers: list[Server] = []
    try:
        for i, (release, port) in enumerate(((stable, 8081), (canary, 8082))):
            log = logs[i] if logs else None
            servers.append(Server(release, port, command=command, models=models, env=envs[i], log=log))
            on_server(servers[-1])
        urls = [server.wait().url for server in servers]
        ids = [release_id(release, root) for release in (stable, canary)]
        store = Store(db)
        try:
            store.set_stable(ids[0])  # so that the gateway has an answer from its first request
            backends = {ids[0]: (stable, urls[0]), ids[1]: (canary, urls[1])}
            with _gateway(db, backends, root) as url:
                pair = (stable, urls[0]), (canary, urls[1])
                controller = Controller(store, contract, *pair, probes, root=root, gateway_url=url)
                with _traffic(url, inputs) as count:
                    decision = controller.run()
            return {"decision": decision, "rollout_id": controller.rollout_id, "traffic": count}
        finally:
            store.close()
    finally:
        for server in reversed(servers):
            server.stop()
