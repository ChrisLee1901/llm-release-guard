"""The preregistered experiment of phase 9: 40 releases, one split file, one protocol. No model is called."""

import importlib.util
import json
import tomllib
from pathlib import Path

import pytest

from lrg.core.config import load_release, release_id
from lrg.run.prompt import build_request
from lrg.run.runner import load_examples, load_split
from lrg.run.server import server_args

ROOT = Path(__file__).parents[1]
GATE = ROOT / "experiments" / "gate"
RELEASES = {p.stem: load_release(p) for p in sorted((GATE / "releases").glob("*.toml"))}
SPLIT = tomllib.loads((GATE / "split.toml").read_text(encoding="utf-8"))
HELD_OUT = [name for names in SPLIT["held-out"].values() for name in names]
PUBLISHED = [load_release(p) for p in sorted((ROOT / "releases").glob("*/*.toml"))]
STABLE = {r.contract: r for r in PUBLISHED if r.name == "stable"}
TABLES = ("model", "prompt", "sampling", "server")


def changes(release):
    """{(table, key): value} that stable does not have."""
    stable = STABLE[release.contract]
    return {
        (t, k): getattr(release, t).get(k)
        for t in TABLES
        for k in getattr(release, t).keys() | getattr(stable, t).keys()
        if getattr(release, t).get(k) != getattr(stable, t).get(k)
    }


def test_the_split_names_every_release_once_with_the_planned_counts():
    counts = {side: {family: len(names) for family, names in families.items()} for side, families in SPLIT.items()}
    assert counts == {
        "tune": {"labels-prompt-examples": 5, "tokens-sampling": 4, "quantization": 3, "harmless": 12},
        "held-out": {"chat-template": 3, "old-prompt": 3, "one-group": 2, "harmless": 8},
    }
    names = [name for families in SPLIT.values() for group in families.values() for name in group]
    assert sorted(names) == sorted(RELEASES) and len(set(names)) == 40
    assert sum(r.contract.startswith("massive-") for r in RELEASES.values()) == 30
    assert all(r.name == name for name, r in RELEASES.items())


@pytest.mark.parametrize("name", RELEASES)
def test_the_model_gets_something_else_than_from_stable(name):
    release = RELEASES[name]
    stable = STABLE[release.contract]
    rows = load_split("smoke", ROOT)[:20]
    if not release.contract.startswith("massive-"):
        rows = [{"id": "1", "input": "x", "context": "y", "expected": None}]
    body, other = ([build_request(r, row, load_examples(r, ROOT), ROOT) for row in rows] for r in (release, stable))
    args, other_args = (server_args(r, Path(r.model["sha256"]), 8081) for r in (release, stable))
    # the rerun is there on purpose: it shows the noise of the system, and results are given with and without it
    assert (body != other or args != other_args) == (name != "intent-rerun")
    logical = {key for key in changes(release) if key != ("model", "sha256")}
    # one change each; an old prompt comes with its examples, missing labels leave the schema too, a card is six numbers
    several = {
        "intent-rerun": 0,
        "json-old-prompt": 2,
        "intent-old-prompt": 2,
        "json-missing-labels": 2,
        "json-card-params": 6,
    }
    assert len(logical) == several.get(name, 1)


def test_model_files_are_the_pinned_ones():
    models = [r.model for r in (*PUBLISHED, *RELEASES.values())]
    assert len({(m["file"], m["sha256"], m["revision"]) for m in models}) == len({m["file"] for m in models})


@pytest.mark.parametrize("name", HELD_OUT)
def test_held_out_releases_were_never_run(name):
    release = RELEASES[name]
    ran = [{(t, k): v for t in TABLES for k, v in getattr(r, t).items()} for r in PUBLISHED]
    ran += [changes(r) for n, r in RELEASES.items() if n not in HELD_OUT]
    for key, value in changes(release).items():
        assert all(r.get(key) != value for r in ran), (key, value)
    assert "[INST]" not in release.server.get("chat_template", "")  # seen in Phase 0
    if schema := release.prompt.get("schema"):
        assert "calendar_set" in (ROOT / schema).read_text(encoding="utf-8")  # the calendar group: Phases 0, 3 and 7


@pytest.mark.parametrize(
    "name, group, gone",
    [("json-no-email", "email_", 4), ("intent-no-play", "play_", 5), ("json-missing-labels", "", 10)],
)
def test_labels_missing_from_the_schemas(name, group, gone):
    def labels(release):
        schema = json.loads((ROOT / release.prompt["schema"]).read_text(encoding="utf-8"))
        return schema.get("enum") or schema["properties"]["intent"]["enum"]

    left, everything = labels(RELEASES[name]), labels(STABLE[RELEASES[name].contract])
    dropped = [x for x in everything if x not in left]
    assert left == [x for x in everything if x in left] and len(dropped) == gone
    assert all(x.startswith(group) for x in dropped) and not any(x.startswith(group) for x in left if group)


def test_example_pools_are_what_the_script_builds():
    spec = importlib.util.spec_from_file_location("build_examples", GATE / "build_examples.py")
    assert spec and spec.loader
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    rows = load_split("examples", ROOT)
    pools = build.pools(rows)
    for name, pool in pools.items():
        lines = (GATE / "examples" / f"{name}.jsonl").read_text(encoding="utf-8").split("\n")
        assert [json.loads(line) for line in lines if line] == pool
    wrong = sum(
        a["expected"]["intent"] != b["expected"]["intent"] for a, b in zip(rows, pools["wrong-labels"], strict=True)
    )
    assert 0.28 < wrong / len(rows) < 0.32


def test_the_protocol_registers_every_release_with_its_id_and_side():
    lines = (GATE / "protocol.md").read_text(encoding="utf-8").splitlines()
    for name, release in RELEASES.items():
        (line,) = [x for x in lines if x.startswith(f"| `{name}` |")]
        assert f"`{release_id(release, ROOT)}`" in line
        assert ("| giữ kín |" in line) == (name in HELD_OUT) and ("| chỉnh |" in line) != (name in HELD_OUT)
