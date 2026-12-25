"""What Prometheus reads from the gateway, and the files in ops/ that use it."""

import asyncio
import json
import re
import tomllib
from pathlib import Path

import httpx
import pytest
import yaml
from llama import FakeLlama

from lrg.core.config import load_release, release_id
from lrg.core.types import Row
from lrg.run.prompt import Examples
from lrg.run.runner import load_split
from lrg.serve import gateway
from lrg.serve.store import Store

ROOT = Path(__file__).parents[2]
STABLE = load_release(ROOT / "releases/massive-json/stable.toml")
CANARY = load_release(ROOT / "releases/massive-json/bad-half-labels.toml")
S, C = release_id(STABLE, ROOT), release_id(CANARY, ROOT)
ITEMS = load_split("smoke", ROOT)
ITEM = ITEMS[0]
NAMES = {
    "lrg_requests_total": {"role", "status"},
    "lrg_request_seconds": {"role"},
    "lrg_tokens_total": {"role"},
    "lrg_violations_total": {"role", "code"},
    "lrg_canary_weight": set(),
    "lrg_probe_score": {"role", "metric"},
    "lrg_decisions_total": {"decision"},
    "lrg_paused": set(),
}


@pytest.fixture(scope="module")
def index():
    return Examples(load_split("examples", ROOT))


@pytest.fixture(autouse=True)
def one_index(monkeypatch, index):
    monkeypatch.setattr(gateway, "Examples", lambda rows: index)  # building it takes seconds


@pytest.fixture
def stores(tmp_path):
    """The gateway's connection and the controller's, which is another process in real use."""
    mine, other = Store(tmp_path / "db"), Store(tmp_path / "db")
    mine.set_stable(S)
    yield mine, other
    mine.close()
    other.close()


def serve(store, url="http://127.0.0.1:1", canary_url="http://127.0.0.1:1"):
    return gateway.create_app(store, {S: (STABLE, url), C: (CANARY, canary_url)}, root=ROOT)


def send(app, *requests):
    async def go():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://gateway") as client:
            return [await client.request(*r[:2], **(r[2] if len(r) > 2 else {})) for r in requests]

    return asyncio.run(go())


def scrape(app):
    return send(app, ("GET", "/metrics"))[0].text


def value(text, sample):
    found = re.search(rf"^{re.escape(sample)} (\S+)$", text, re.M)
    return None if found is None else float(found[1])


def ask(user="u"):
    body = {"messages": [{"role": "user", "content": ITEM["input"]}]}
    return ("POST", "/v1/chat/completions", {"json": body, "headers": {"X-User-Id": user}})


def test_requests_are_counted_by_role(stores):
    mine, controller = stores
    with FakeLlama(ITEMS) as stable, FakeLlama(ITEMS, {ITEM["id"]: "garbage"}) as canary:
        app = serve(mine, stable.url, canary.url)
        send(app, ask())  # no rollout: stable
        controller.advance(controller.start(S, C), 100)
        send(app, ask("a-secret-user"))
        text = scrape(app)
    for role in ("stable", "canary"):
        assert value(text, f'lrg_requests_total{{role="{role}",status="200"}}') == 1
        assert value(text, f'lrg_request_seconds_count{{role="{role}"}}') == 1
        assert value(text, f'lrg_tokens_total{{role="{role}"}}') == 9
    assert value(text, 'lrg_violations_total{code="not_json",role="canary"}') == 1
    assert 'lrg_violations_total{code="not_json",role="stable"}' not in text
    assert value(text, "lrg_canary_weight") == 100
    for secret in (S, C, "a-secret-user", ITEM["input"]):
        assert secret not in text


def test_only_the_names_and_labels_of_the_plan(stores):
    mine, controller = stores
    with FakeLlama(ITEMS) as fake:
        app = serve(mine, fake.url, fake.url)
        controller.advance(controller.start(S, C), 100)
        answer(controller, 1, ITEM, ITEM)
        send(app, ask())
        text = scrape(app)
    for line in text.splitlines():
        if line.startswith("#") or "_created" in line or line.startswith("lrg_log_errors"):
            continue
        name, _, labels = line.rsplit(" ", 1)[0].partition("{")
        name = re.sub(r"_(bucket|count|sum)$", "", name)
        assert set(re.findall(r'(\w+)="', labels)) - {"le"} == NAMES[name]
        assert set(re.findall(r'role="(\w+)"', labels)) <= {"stable", "canary"}


def answer(store, rollout_id, item, canary_expected):
    for side, said in (("stable", item), ("canary", canary_expected)):
        output = json.dumps(said["expected"], ensure_ascii=False)
        store.save_probe(rollout_id, side, Row(item["id"], item["input"], output, item["expected"]))


def test_state_the_controller_wrote(stores):
    mine, controller = stores
    app = serve(mine)
    text = scrape(app)
    assert value(text, "lrg_canary_weight") == 0 and value(text, "lrg_paused") == 0
    assert "lrg_probe_score{" not in text
    for decision in ("PROMOTE", "HOLD", "ROLLBACK", "PAUSE"):
        assert value(text, f'lrg_decisions_total{{decision="{decision}"}}') == 0

    rollout = controller.start(S, C)
    controller.advance(rollout, 10)
    wrong = {**ITEMS[1], "expected": {**ITEMS[1]["expected"], "intent": "no_such_intent"}}
    answer(controller, rollout, ITEMS[0], ITEMS[0])
    answer(controller, rollout, ITEMS[1], wrong)
    controller.save_probe(rollout, "stable", Row(ITEMS[2]["id"], ITEMS[2]["input"], ""))  # no pair yet
    text = scrape(app)
    assert value(text, "lrg_canary_weight") == 10
    assert value(text, 'lrg_probe_score{metric="intent",role="stable"}') == 1
    assert value(text, 'lrg_probe_score{metric="intent",role="canary"}') == 0.5
    assert value(text, 'lrg_probe_score{metric="slots_f1",role="canary"}') == 1

    controller.pause(rollout, [], {})
    text = scrape(app)
    assert value(text, "lrg_paused") == 1 and value(text, 'lrg_decisions_total{decision="PAUSE"}') == 1
    controller.append_event("resume", {}, rollout)
    assert value(scrape(app), "lrg_paused") == 0

    controller.finish(rollout, "ROLLBACK", ["worse:intent"])
    text = scrape(app)
    assert value(text, 'lrg_decisions_total{decision="ROLLBACK"}') == 1
    assert value(text, "lrg_canary_weight") == 0
    assert value(text, 'lrg_probe_score{metric="intent",role="canary"}') == 0.5  # still says why


def test_probe_rows_that_cannot_be_scored_do_not_break_the_scrape(stores, monkeypatch):
    mine, controller = stores
    app = serve(mine)
    answer(controller, controller.start(S, C), ITEM, ITEM)
    monkeypatch.setattr(gateway, "score_pairs", lambda *args: 1 / 0)
    text = scrape(app)
    assert "lrg_probe_score{" not in text and value(text, "lrg_canary_weight") == 0


def ops(name):
    return (ROOT / "ops" / name).read_text(encoding="utf-8")


def test_prometheus_scrapes_the_gateway_and_both_llama_servers():
    config = yaml.safe_load(ops("prometheus.yml"))
    targets = [t for job in config["scrape_configs"] for c in job["static_configs"] for t in c["targets"]]
    assert targets == ["gateway:8080", "llama-stable:8080", "llama-canary:8080"]
    assert config["rule_files"] == ["alerts.yml"]


def test_alerts_and_dashboard_use_metrics_that_exist():
    rules = [r for group in yaml.safe_load(ops("alerts.yml"))["groups"] for r in group["rules"]]
    assert [r["alert"] for r in rules] == ["CanaryRemoved", "PausedTooLong", "StableErrors"]
    assert rules[1]["for"] == "5m" and "> 0.05" in rules[2]["expr"]
    dashboard = json.loads(ops("grafana/dashboards/lrg.json"))
    queries = [t["expr"] for panel in dashboard["panels"] for t in panel.get("targets", [])]
    for expr in [r["expr"] for r in rules] + queries:
        used = {re.sub(r"_(bucket|count|sum)$", "", m) for m in re.findall(r"lrg_\w+", expr)}
        assert used and used <= set(NAMES)
    assert sorted({p["gridPos"]["y"] for p in dashboard["panels"]}) == [0, 8, 16, 24]
    # the allowed level on the dashboard is the margin of the contract the stack ships with
    margin = tomllib.loads((ROOT / "contracts/massive-json.toml").read_text(encoding="utf-8"))["margin"]
    assert [q for q in queries if q.endswith(f"- {margin}")]


def test_the_dashboard_is_loaded_from_files():
    source = yaml.safe_load(ops("grafana/provisioning/datasources/prometheus.yml"))["datasources"][0]
    provider = yaml.safe_load(ops("grafana/provisioning/dashboards/files.yml"))["providers"][0]
    assert source["url"] == "http://prometheus:9090"
    assert provider["options"]["path"] == "/var/lib/grafana-dashboards"
    text = ops("grafana/dashboards/lrg.json")
    assert set(re.findall(r'"uid": "(\w+)"', text)) == {source["uid"], "lrg"}


def test_a_series_has_the_same_colour_in_every_panel():
    panels = {p["title"]: p for p in json.loads(ops("grafana/dashboards/lrg.json"))["panels"]}
    colours: dict[str, set[str]] = {}
    for panel in panels.values():
        overrides = panel.get("fieldConfig", {}).get("overrides", [])
        for target in panel.get("targets", []):
            name = re.sub(r"{{(status|code)}}", "x", target["legendFormat"])
            names = ["stable", "canary"] if name.startswith("{{role}}") else [name]
            if name.startswith("{{decision}}"):
                names = ["PROMOTE", "HOLD", "ROLLBACK", "PAUSE"]
            for series in names:
                shown = name.replace("{{role}}", series) if "{{role}}" in name else series
                found = [
                    o["properties"][0]["value"]["fixedColor"]
                    for o in overrides
                    if (o["matcher"]["id"] == "byName" and o["matcher"]["options"] == shown)
                    or (o["matcher"]["id"] == "byRegexp" and re.search(o["matcher"]["options"].strip("/"), shown))
                ]
                assert len(found) == 1, (panel["title"], shown, found)
                colours.setdefault(series, set()).add(found[0])
    assert all(len(c) == 1 for c in colours.values()), colours
    assert colours["stable"] != colours["canary"]


def test_empty_counts_read_zero_and_the_dashboard_says_where_the_reason_is():
    panels = json.loads(ops("grafana/dashboards/lrg.json"))["panels"]
    empty = {
        p["title"]: p["fieldConfig"]["defaults"].get("noValue")
        for p in panels
        if p["title"] in ("Failed calls", "Violations")
    }
    assert empty == {"Failed calls": "0", "Violations": "0"}
    text = [p for p in panels if p["type"] == "text"]
    assert len(text) == 1 and "event log" in text[0]["options"]["content"]
