"""OpenAI-compatible front door: sends each request to the stable or the canary release.

The Store is used from the event loop only; only the calls that block go to a thread.
No request or response content is stored or logged, and no metric label carries it, a user id or a release id.
"""

import copy
import hashlib
import json
import re
import sqlite3
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from statistics import fmean
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from starlette.requests import ClientDisconnect

from lrg.core.config import load_contract
from lrg.core.evaluators import _violations
from lrg.core.gate import score_pairs
from lrg.core.io import pair
from lrg.core.text import loads
from lrg.core.types import Contract, Release, Row
from lrg.run.client import TIMEOUT, chat
from lrg.run.prompt import Examples, build_request
from lrg.run.runner import load_split
from lrg.serve.store import Store

LIMIT = 64 * 1024
TYPES = {"object": dict, "array": list, "string": str}


def bucket(user: str) -> int:
    """0..99, the same in every process; the canary takes the buckets below its weight."""
    return int.from_bytes(hashlib.sha256(user.encode()).digest()[:8]) % 100


def _fits(value: Any, schema: dict) -> bool:
    # shortcut: only the keywords contracts/schemas uses; add jsonschema when a release needs more
    if "enum" in schema and value not in schema["enum"]:
        return False
    if "type" in schema and not isinstance(value, TYPES[schema["type"]]):
        return False
    if isinstance(value, dict):
        properties, other = schema.get("properties", {}), schema.get("additionalProperties", {})
        if not set(schema.get("required", [])) <= set(value):
            return False
        return all(
            _fits(v, properties[k]) if k in properties else other is not False and _fits(v, other or {})
            for k, v in value.items()
        )
    return all(_fits(v, schema.get("items", {})) for v in value) if isinstance(value, list) else True


def violation(reply: dict[str, Any], schema: dict | None) -> str | None:
    """What can be said to be wrong with an answer when there is no expected one."""
    if reply["finish_reason"] == "unparsed":
        return "unparsed"
    if not reply.get("tool_calls"):
        row = Row("", "", reply["output"], finish_reason=reply["finish_reason"])
        if found := next(_violations(row, {}), None):
            return found
    if schema is not None:
        try:
            value = loads(reply["output"])
        except ValueError:
            return "not_json"
        if not _fits(value, schema):
            return "schema"
    return None


def _status(reply):
    if "error" not in reply:
        return 200
    if found := re.match(r"(?:rejected: )?HTTP (\d+)", reply["error"]):
        return int(found[1])
    return 502 if reply["error"].startswith("bad reply") else 0


def _rejected(reply):
    """The model server refused the request itself (its 400)."""
    return reply.get("error", "").startswith("rejected:")


def _error(status, message):
    return JSONResponse({"error": {"message": message}}, status)


def _question(raw):
    """(the last user message, None), or (None, what is wrong with the body)."""
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        return None, "body is not valid JSON"
    if not isinstance(body, dict):
        return None, "body must be a JSON object"
    if body.get("stream"):
        return None, "stream=true is not supported: the whole answer is checked before it is returned"
    messages = body.get("messages")
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        return None, "messages must be a list of objects"
    content = next((m.get("content") for m in reversed(messages) if m.get("role") == "user"), None)
    if not isinstance(content, str) or not content:
        return None, "messages needs a user message with non-empty text content"
    return content, None


class _RolloutMetrics:
    """What the controller, another process, wrote to the Store; read again on every scrape."""

    def __init__(self, store: Store, contract: Contract):
        self.store, self.contract = store, contract

    def collect(self):
        pointer, rollout, events = self.store.pointer(), self.store.rollout(), self.store.events()
        yield GaugeMetricFamily("lrg_canary_weight", "Percent of traffic on the canary", pointer[2] if pointer else 0)

        running = rollout["id"] if rollout and rollout["status"] == "active" else None
        waits = [e["kind"] for e in events if e["rollout_id"] == running and e["kind"] in ("pause", "resume")]
        yield GaugeMetricFamily("lrg_paused", "1 while the active rollout is paused", waits[-1:] == ["pause"])

        made = [e["data"]["outcome"] for e in events if e["kind"] == "finish"]
        made += ["PAUSE" for e in events if e["kind"] == "pause"]
        decisions = CounterMetricFamily("lrg_decisions", "Rollout decisions in this database", labels=["decision"])
        for decision in ("PROMOTE", "HOLD", "ROLLBACK", "PAUSE"):  # from 0, so that increase() sees the first one
            decisions.add_metric([decision], made.count(decision))
        yield decisions

        scores = GaugeMetricFamily("lrg_probe_score", "Mean probe score, newest rollout", labels=["role", "metric"])
        if rollout:
            try:
                self._score(rollout["id"], scores)
            except Exception:  # the controller reports a broken evaluator; the other numbers must still be read
                pass
        yield scores

    def _score(self, rollout_id: int, scores: GaugeMetricFamily) -> None:
        # shortcut: scores up to 900 pairs on the event loop at each scrape; cache by row count if that gets slow
        stable, canary = (self.store.probes(rollout_id, side) for side in ("stable", "canary"))
        both = [i for i in stable if i in canary]
        if not both:
            return
        pairs = score_pairs(self.contract, pair([stable[i] for i in both], [canary[i] for i in both]))
        for metric in self.contract.primary:
            scores.add_metric(["stable", metric], fmean(p.stable.values[metric] for p in pairs))
            scores.add_metric(["canary", metric], fmean(p.candidate.values[metric] for p in pairs))


def create_app(
    store: Store,
    backends: Mapping[str, tuple[Release, str]],
    *,
    root: Path = Path(),
    timeout: float = TIMEOUT,
) -> FastAPI:
    """backends: release_id -> (release, llama-server base URL). The Store must belong to the serving thread."""
    needs_examples = any(r.prompt.get("examples") for r, _ in backends.values())
    examples = Examples(load_split("examples", root)) if needs_examples else None

    def request_body(release, text):
        own = copy.copy(examples)
        if own:
            own.cache = {}  # the shared cache would keep every user's text in memory
        return build_request(release, {"input": text}, own, root)

    schemas = {}
    for rid, (release, _) in backends.items():
        request_body(release, "x")  # a release that cannot be prompted from the text alone must fail here
        path = release.prompt.get("schema")
        schemas[rid] = json.loads((root / path).read_text(encoding="utf-8")) if path else None

    registry = CollectorRegistry()
    requests = Counter("lrg_requests", "Backend calls", ["role", "status"], registry=registry)
    buckets = (0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 40, 80)  # a model on a CPU takes seconds
    seconds = Histogram("lrg_request_seconds", "Backend call time", ["role"], registry=registry, buckets=buckets)
    tokens = Counter("lrg_tokens", "Completion tokens", ["role"], registry=registry)
    violations = Counter("lrg_violations", "Answers that break a rule", ["role", "code"], registry=registry)
    log_errors = Counter("lrg_log_errors", "Requests that could not be recorded", registry=registry)
    # both sides of a rollout have the same contract
    contract = load_contract(root / "contracts" / f"{next(iter(backends.values()))[0].contract}.toml")
    registry.register(_RolloutMetrics(store, contract))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def record(rollout_id, rid, reply):
        try:
            store.log_request(
                rollout_id,
                rid,
                status=_status(reply),
                latency_ms=reply.get("latency_ms"),
                tokens=reply.get("completion_tokens"),
                violation=reply.get("violation"),
            )
        except sqlite3.OperationalError:  # a locked or full database must not cost the user the answer
            log_errors.inc()

    async def ask(rid, text, role):
        """One call to one release. No backend for it counts as no answer."""
        start = time.perf_counter()
        reply: dict[str, Any]
        if rid in backends:
            release, url = backends[rid]
            # shortcut: at most 40 calls wait at once (anyio's threads); use an async client under real load
            reply = await run_in_threadpool(lambda: chat(url, request_body(release, text), timeout))
        else:
            reply = {"output": "", "error": "connection: no backend"}
        requests.labels(role, str(_status(reply))).inc()
        seconds.labels(role).observe(time.perf_counter() - start)
        tokens.labels(role).inc(reply.get("completion_tokens") or 0)
        if "error" not in reply and (found := violation(reply, schemas[rid])):
            reply["violation"] = found
            violations.labels(role, found).inc()
        return reply

    @app.post("/v1/chat/completions")
    async def completions(request: Request):
        raw = bytearray()
        try:
            async for chunk in request.stream():  # counted as it arrives: Content-Length may be absent or wrong
                raw += chunk
                if len(raw) > LIMIT:
                    return _error(413, "body is over 64 KB")
        except ClientDisconnect:
            return _error(400, "the body did not arrive")
        text, problem = _question(raw)
        if text is None:
            return _error(400, problem)

        # read on every request, so a rollback holds from the next one
        rollout = store.active()
        if rollout:
            rollout_id, rid = rollout["id"], rollout["stable_id"]
            user = request.headers.get("X-User-Id") or request.headers.get("X-Request-Id") or uuid.uuid4().hex
            if bucket(user) < rollout["weight"]:
                rid = rollout["canary_id"]
        else:
            pointer = store.pointer()
            if pointer is None:
                return _error(503, "no release is being served yet")
            rollout_id, rid = None, pointer[0]

        role = "canary" if rollout and rid == rollout["canary_id"] else "stable"
        first, reply = None, await ask(rid, text, role)
        if "error" in reply and rollout and role == "canary":
            first = rid, reply
            rid = rollout["stable_id"]
            reply = await ask(rid, text, "stable")
        # what stable rejects is the client's fault: recorded outside the rollout, so it counts against neither side
        if first:
            record(None if _rejected(reply) and _rejected(first[1]) else rollout_id, *first)
        record(None if _rejected(reply) else rollout_id, rid, reply)
        if "error" in reply:
            if _rejected(reply):
                return _error(400, "the model server rejected this request, the input may be too long")
            return _error(503, "no release could answer")

        message = {"role": "assistant", "content": reply["output"]}
        if reply.get("tool_calls"):
            message["tool_calls"] = reply["tool_calls"]
        answer = {
            "id": f"chatcmpl-{uuid.uuid4().hex}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": rid,
            "choices": [{"index": 0, "message": message, "finish_reason": reply["finish_reason"]}],
            "usage": {"completion_tokens": reply.get("completion_tokens")},
        }
        return JSONResponse(answer, headers={"X-LRG-Release": rid})

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    return app
