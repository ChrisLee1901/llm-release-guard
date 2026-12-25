"""The prompts are Phase 0's, byte for byte: its job ids hash the exact requests it sent."""

import json
import re
from pathlib import Path

import pytest

from lrg.core.config import ConfigError, load_contract, load_release, release_id
from lrg.run.prompt import Examples, build_messages, build_request
from lrg.run.runner import load_split
from lrg.run.server import server_args

ROOT = Path(__file__).parents[2]
RELEASES = sorted((ROOT / "releases").glob("*/*.toml"))


@pytest.fixture(scope="module")
def examples():
    return Examples(load_split("examples", ROOT))


@pytest.fixture(scope="module")
def phase0():
    """Phase 0's own code, which must keep giving the ids of the run it made."""
    with pytest.MonkeyPatch.context() as m:
        m.syspath_prepend(str(ROOT / "kaggle" / "src"))
        import experiment
        import phase0

        yield phase0, experiment


# release -> (its name in Phase 0, the job id in runs/phase0/a/results.zip)
SAME_AS_PHASE0 = {
    "stable": ("stable", "d4e1a3c8fb42-smoke-0ad885ffd4bb-b13701"),
    "good-reworded": ("reworded", "f40078d51818-smoke-0ad885ffd4bb-b13701"),
    "good-better-quant": ("better-quant", "d68735ee101e-smoke-167183aecc07-b13701"),
    "bad-half-labels": ("half-labels", "d27966a3b998-smoke-0ad885ffd4bb-b13701"),
    "bad-wrong-template": ("wrong-template", "e73757edba03-smoke-0ad885ffd4bb-b13701"),
    "bad-q2": ("q2", "bf00fd5a943d-smoke-8d992fef3b0b-b13701"),
}


@pytest.mark.parametrize("name", SAME_AS_PHASE0)
def test_requests_are_the_ones_phase0_sent(name, examples, phase0):
    p0, experiment = phase0
    variant, ran = SAME_AS_PHASE0[name]
    release = load_release(ROOT / "releases" / "massive-json" / f"{name}.toml")
    rows = load_split("smoke", ROOT)
    bodies = {r["id"]: build_request(release, r, examples, ROOT) for r in rows}
    prompts = {i: b.pop("messages") for i, b in bodies.items()}
    request = bodies[rows[0]["id"]]
    assert all(b == request for b in bodies.values())
    args = server_args(release, Path("m.gguf"), 8081)
    assert args[:6] == ["-m", "m.gguf", "--host", "127.0.0.1", "--port", "8081"]
    config = {"model": release.model["file"], "server": args[6:], "request": request}

    cell = {"model": "Qwen3.5-0.8B-Q8_0.gguf", "path": "chat-schema", "prompt": "P3"}
    old = experiment.variant_jobs(cell, rows, "smoke")[variant]
    assert prompts == old["prompts"]
    # not sorted: the property order inside a schema decides the grammar
    assert json.dumps(request["response_format"]) == json.dumps(old["config"]["request"]["response_format"])
    assert p0.job_id(config, "smoke", prompts) == ran
    assert release.model["sha256"] == p0.MODELS[release.model["file"]][2]
    assert (release.model["repo"], release.model["revision"]) == p0.MODELS[release.model["file"]][:2]


def test_every_release_builds_a_request_for_its_contract(examples):
    assert len(RELEASES) >= 14
    split = {"qa-short": "xquad", "tool-call": "bfcl"}
    contracts = {"ci": "ci-massive"}
    for path in RELEASES:
        release = load_release(path)
        assert release.contract == contracts.get(path.parent.name, path.parent.name)
        load_contract(ROOT / "contracts" / f"{release.contract}.toml")
        item = load_split(split.get(release.contract, "smoke"), ROOT)[0]
        body = build_request(release, item, examples, ROOT)
        assert body["temperature"] == 0 and body["presence_penalty"] == 0 and body["seed"] == 0
        assert body["chat_template_kwargs"] == {"enable_thinking": False}
        assert item["input"] in body["messages"][-1]["content"]
        assert "{" not in body["messages"][-1]["content"].split("\n")[-1]


def test_every_release_differs_from_its_stable_one_and_known_bad_exists():
    ids = {p: release_id(load_release(p), ROOT) for p in RELEASES}
    assert len(set(ids.values())) == len(ids)
    contracts = sorted((ROOT / "contracts").glob("*.toml"))
    assert len(contracts) == 6
    for path in contracts:
        contract = load_contract(path)
        assert contract.name == path.stem
        if path.stem == "ci-massive":  # compares two branches, so it has no known bad release of its own
            continue
        assert contract.known_bad and ROOT / contract.known_bad in ids
        assert ROOT / "releases" / path.stem / "stable.toml" in ids


# changing an anchor needs an ADR (docs/adr/0006-anchor.md), then a new id here
ANCHORS = {
    "massive-json": "61a1878b8f26",
    "massive-intent": "fd79a0212aae",
    "qa-short": "db451f9e5490",
    "summary-free": "69ec267061f8",
    "tool-call": "a03b61464433",
}


@pytest.mark.parametrize("contract", ["massive-json", "massive-intent", "qa-short", "summary-free", "tool-call"])
def test_anchor_is_the_one_an_adr_chose(contract):
    anchor = load_release(ROOT / "releases" / contract / "anchor.toml")
    assert (anchor.name, anchor.contract) == ("anchor", contract)
    assert release_id(anchor, ROOT) == ANCHORS[contract]


def labels(path):
    schema = json.loads((ROOT / path).read_text(encoding="utf-8"))
    return schema["enum"] if "enum" in schema else schema["properties"]["intent"]["enum"]


@pytest.mark.parametrize("contract", ["massive-json", "massive-intent"])
def test_half_labels_drops_enough_and_leaves_no_way_to_see_the_labels(contract):
    bad = load_release(ROOT / "releases" / contract / "bad-half-labels.toml")
    stable = load_release(ROOT / "releases" / contract / "stable.toml")
    kept, everything = labels(bad.prompt["schema"]), labels(stable.prompt["schema"])
    assert (len(kept), len(everything), bad.prompt["examples"]) == (30, 60, 0)
    system = (ROOT / bad.prompt["system"]).read_text(encoding="utf-8")
    dropped = set(everything) - set(kept)
    assert not dropped & set(re.findall(r"\w+", system)) and all(k in system for k in kept)
    assert sum(r["expected"]["intent"] in dropped for r in load_split("smoke", ROOT)) >= 40


def test_bad_calendar_changes_only_the_schema():
    a, b = (load_release(ROOT / "releases/massive-json" / f"{n}.toml") for n in ("stable", "bad-calendar"))
    assert (a.model, a.sampling, a.server) == (b.model, b.sampling, b.server)
    assert {k for k in a.prompt if a.prompt[k] != b.prompt[k]} == {"schema"}
    gone = set(labels(a.prompt["schema"])) - set(labels(b.prompt["schema"]))
    assert len(gone) == 3 and all(x.startswith("calendar_") for x in gone)


def test_context_and_tools_reach_the_model():
    question = load_split("xquad", ROOT)[0]
    good, bad = (load_release(ROOT / f"releases/qa-short/{n}.toml") for n in ("stable", "bad-no-context"))
    assert question["context"] in build_messages(good, question, [], ROOT)[1]["content"]
    assert question["context"] not in build_messages(bad, question, [], ROOT)[1]["content"]

    row = load_split("bfcl", ROOT)[0]
    good, bad = (load_release(ROOT / f"releases/tool-call/{n}.toml") for n in ("stable", "bad-renamed-tool"))
    assert build_request(good, row, None, ROOT)["tools"] == row["tools"]
    renamed = build_request(bad, row, None, ROOT)["tools"][0]["function"]
    original = row["tools"][0]["function"]
    assert renamed["name"] != original["name"]
    assert {**renamed, "name": original["name"]} == original


def test_a_placeholder_inside_user_text_is_not_expanded():
    release = load_release(ROOT / "releases/qa-short/stable.toml")
    item = {"id": "1", "input": "{context} là gì?", "context": "A {input} B"}
    assert build_messages(release, item, [], ROOT)[1]["content"].count("A {input} B") == 1


def test_a_typo_in_a_release_is_refused(tmp_path):
    text = (ROOT / "releases/massive-json/stable.toml").read_text(encoding="utf-8")
    path = tmp_path / "r.toml"
    path.write_text(text.replace("examples = 8", "exmaples = 8"), encoding="utf-8")
    with pytest.raises(ConfigError, match="exmaples"):
        build_request(load_release(path), {"id": "1", "input": "x"}, None, ROOT)
