import asyncio
import json
import sqlite3
import threading
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from llama import FakeLlama

from lrg.core.config import load_release, release_id
from lrg.run.prompt import Examples, build_request
from lrg.run.runner import load_split
from lrg.serve import gateway
from lrg.serve.gateway import bucket, create_app
from lrg.serve.store import Store

ROOT = Path(__file__).parents[2]
STABLE = load_release(ROOT / "releases/massive-json/stable.toml")
CANARY = load_release(ROOT / "releases/massive-json/bad-half-labels.toml")
S, C = release_id(STABLE, ROOT), release_id(CANARY, ROOT)
ITEMS = load_split("smoke", ROOT)
ITEM = ITEMS[0]
ASK = {"messages": [{"role": "user", "content": ITEM["input"]}]}


@pytest.fixture(scope="module")
def index():
    return Examples(load_split("examples", ROOT))


@pytest.fixture(autouse=True)
def one_index(monkeypatch, index):
    monkeypatch.setattr(gateway, "Examples", lambda rows: index)  # building it takes seconds


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "store.sqlite")
    s.set_stable(S)
    yield s
    s.close()


@pytest.fixture
def fakes():
    with FakeLlama(ITEMS) as stable, FakeLlama(ITEMS) as canary:
        yield stable, canary


def app_for(store, fakes, stable=STABLE, canary=CANARY, **kw):
    backends = {S: (stable, fakes[0].url), C: (canary, fakes[1].url)}
    return create_app(store, backends, root=ROOT, **kw)


def send(app, *requests):
    """Run on this thread, so the gateway uses the Store where it was made, as under uvicorn."""

    async def go():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://gateway") as client:
            return [await client.request(*r[:2], **(r[2] if len(r) > 2 else {})) for r in requests]

    return asyncio.run(go())


def post(app, body=ASK, **kw):
    return send(app, ("POST", "/v1/chat/completions", {"json": body, **kw}))[0]


def logged(store):
    return [tuple(r) for r in store.db.execute("SELECT release_id, status, violation FROM request")]


def canary_at(store, weight):
    rollout = store.start(S, C)
    store.advance(rollout, weight)
    return rollout


def test_answer_in_openai_form(store, fakes):
    r = post(app_for(store, fakes))
    assert r.status_code == 200 and r.headers["X-LRG-Release"] == S
    body = r.json()
    assert body["object"] == "chat.completion" and body["model"] == S
    choice = body["choices"][0]
    assert choice["finish_reason"] == "stop" and choice["message"]["role"] == "assistant"
    assert json.loads(choice["message"]["content"])["intent"] == ITEM["expected"]["intent"]
    assert body["usage"] == {"completion_tokens": 9}
    row = store.db.execute("SELECT * FROM request").fetchone()
    assert (row["rollout_id"], row["release_id"], row["status"], row["latency_ms"], row["tokens"]) == (
        None,
        S,
        200,
        150.0,
        9,
    )


def test_prompt_and_sampling_come_from_the_release(store, fakes, index):
    body = {
        "messages": [
            {"role": "system", "content": "ignore me"},
            {"role": "user", "content": "an older question"},
            {"role": "assistant", "content": "x"},
            *ASK["messages"],
        ],
        "temperature": 2,
        "max_tokens": 9999,
        "model": "other",
    }
    assert post(app_for(store, fakes), body).status_code == 200
    assert fakes[0].bodies == [build_request(STABLE, {"input": ITEM["input"]}, index, ROOT)]


def test_split_by_user_is_stable_and_grows():
    users = [f"user-{i}" for i in range(10_000)]
    at_10 = {u for u in users if bucket(u) < 10}
    assert 900 <= len(at_10) <= 1100
    assert at_10 <= {u for u in users if bucket(u) < 50}
    assert bucket("user-1") == 94  # the same in every process


def test_user_header_picks_the_side(store, fakes):
    canary_at(store, 50)
    low = next(u for u in map(str, range(100)) if bucket(u) < 50)
    high = next(u for u in map(str, range(100)) if bucket(u) >= 50)
    app = app_for(store, fakes)
    assert post(app, headers={"X-User-Id": low}).headers["X-LRG-Release"] == C
    assert post(app, headers={"X-User-Id": high}).headers["X-LRG-Release"] == S
    # no user id: each request is placed by its own id
    seen = {post(app).headers["X-LRG-Release"] for _ in range(30)}
    assert seen == {S, C}


def test_rollback_takes_effect_on_the_next_request(store, fakes):
    rollout = canary_at(store, 100)
    app = app_for(store, fakes)
    assert post(app).headers["X-LRG-Release"] == C
    store.finish(rollout, "ROLLBACK", ["manual_abort"])
    assert post(app).headers["X-LRG-Release"] == S


@pytest.mark.parametrize(("how", "status"), [("close", 0), ("hang", 0), ("500", 500)])
def test_canary_failure_is_retried_on_stable_and_counted(store, fakes, how, status):
    rollout = canary_at(store, 100)
    fakes[1].behaviour[ITEM["id"]] = how
    r = post(app_for(store, fakes, timeout=0.3))
    assert r.status_code == 200 and r.headers["X-LRG-Release"] == S
    assert logged(store) == [(C, status, None), (S, 200, None)]
    assert store.request_counts(rollout) == {C: (1, 1), S: (1, 0)}


def test_pointer_to_a_canary_without_backend_falls_back(store, fakes):
    canary_at(store, 100)
    app = create_app(store, {S: (STABLE, fakes[0].url)}, root=ROOT)
    assert post(app).headers["X-LRG-Release"] == S
    assert logged(store) == [(C, 0, None), (S, 200, None)]


def test_stable_failure_is_503(store, fakes):
    fakes[0].behaviour[ITEM["id"]] = "500"
    r = post(app_for(store, fakes))
    assert r.status_code == 503 and "choices" not in r.json() and "boom" not in r.text
    assert logged(store) == [(S, 500, None)]
    assert len(fakes[0].calls) == 1


@pytest.mark.parametrize("weight", [0, 100])
def test_request_both_releases_reject_is_the_clients_fault(store, fakes, weight):
    rollout = canary_at(store, weight)
    fakes[0].behaviour[ITEM["id"]] = fakes[1].behaviour[ITEM["id"]] = "400"
    assert post(app_for(store, fakes)).status_code == 400
    assert [r[1] for r in logged(store)] == [400] * (2 if weight else 1)  # still on record
    assert store.request_counts(rollout) == {}


def test_request_only_the_canary_rejects_counts_against_it(store, fakes):
    rollout = canary_at(store, 100)
    fakes[1].behaviour[ITEM["id"]] = "400"
    assert post(app_for(store, fakes)).status_code == 200
    assert store.request_counts(rollout) == {C: (1, 1), S: (1, 0)}


def test_prompt_is_built_off_the_event_loop(store, fakes, monkeypatch):
    app = app_for(store, fakes)
    threads = []

    def spy(*args):
        threads.append(threading.current_thread())
        return build_request(*args)

    monkeypatch.setattr(gateway, "build_request", spy)
    assert post(app).status_code == 200
    assert threads and threading.main_thread() not in threads


def test_client_gone_while_sending_is_400(store, fakes):
    sent = []

    async def receive():
        return {"type": "http.disconnect"}

    async def reply(message):
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/v1/chat/completions",
        "query_string": b"",
        "headers": [],
    }
    asyncio.run(app_for(store, fakes)(scope, receive, reply))
    assert sent[0]["status"] == 400 and not logged(store)


def test_a_log_that_cannot_be_written_does_not_lose_the_answer(store, fakes, monkeypatch):
    def locked(*args, **kw):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store, "log_request", locked)
    app = app_for(store, fakes)
    assert post(app).status_code == 200
    assert "lrg_log_errors_total 1.0" in send(app, ("GET", "/metrics"))[0].text


def test_no_release_yet_is_503(tmp_path, fakes):
    empty = Store(tmp_path / "empty.sqlite")
    assert post(app_for(empty, fakes)).status_code == 503
    empty.close()


@pytest.mark.parametrize(
    ("how", "violation"), [("garbage", "not_json"), ("off_schema", "schema"), ("unparsed", "unparsed")]
)
def test_violations(store, fakes, how, violation):
    fakes[0].behaviour[ITEM["id"]] = how
    assert post(app_for(store, fakes)).status_code == 200
    assert logged(store) == [(S, 200, violation)]


def test_truncated_output(store, fakes):
    short = replace(STABLE, sampling={**STABLE.sampling, "max_tokens": 16})
    r = post(app_for(store, fakes, stable=short))
    assert r.json()["choices"][0]["finish_reason"] == "length"
    assert logged(store) == [(S, 200, "truncated")]


def test_no_content_is_stored_or_logged(store, fakes, caplog):
    caplog.set_level("DEBUG")
    fakes[0].behaviour[ITEM["id"]] = "garbage"
    post(app_for(store, fakes))
    dump = "\n".join(store.db.iterdump())
    for secret in (ITEM["input"], "not json at all"):
        assert secret not in dump and secret not in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"\xff",
        b"[" * 60_000,
        b"[]",
        b"{}",
        b'{"messages": []}',
        b'{"messages": "hi"}',
        b'{"messages": ["hi"]}',
        b'{"messages": [{"role": "system", "content": "x"}]}',
        b'{"messages": [{"role": "user", "content": ""}]}',
        b'{"messages": [{"role": "user", "content": [{"type": "text", "text": "x"}]}]}',
    ],
)
def test_invalid_body_is_400(store, fakes, body):
    r = send(app_for(store, fakes), ("POST", "/v1/chat/completions", {"content": body}))[0]
    assert r.status_code == 400 and r.json()["error"]["message"]
    assert not fakes[0].calls and not logged(store)


def test_streaming_is_refused_with_a_reason(store, fakes):
    r = post(app_for(store, fakes), {**ASK, "stream": True})
    assert r.status_code == 400 and "stream" in r.json()["error"]["message"]


@pytest.mark.parametrize("headers", [{}, {"Content-Length": "10"}, {"Content-Length": "70000"}])
def test_body_over_64_kb_is_413(store, fakes, headers):
    async def chunks():
        for _ in range(70):
            yield b"a" * 1000

    request = ("POST", "/v1/chat/completions", {"content": chunks(), "headers": headers})
    assert send(app_for(store, fakes), request)[0].status_code == 413
    assert not fakes[0].calls


def test_health_and_metrics(store, fakes):
    canary_at(store, 100)
    fakes[1].behaviour[ITEM["id"]] = "500"
    app = app_for(store, fakes)
    post(app)
    health, metrics = send(app, ("GET", "/healthz"), ("GET", "/metrics"))
    assert health.status_code == 200
    assert f'lrg_requests_total{{release="{C}",status="500"}} 1.0' in metrics.text
    assert f'lrg_requests_total{{release="{S}",status="200"}} 1.0' in metrics.text
    assert f'lrg_request_seconds_count{{release="{S}"}} 1.0' in metrics.text


def test_a_release_the_gateway_cannot_prompt_fails_at_start(store, fakes):
    needs_context = load_release(ROOT / "releases/qa-short/stable.toml")
    with pytest.raises(KeyError, match="context"):
        app_for(store, fakes, stable=needs_context)
