"""Conversion rules on made-up records, then mechanical checks of the committed split files. No network."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import build_data as build
import pytest

from lrg.core.evaluators import evaluate
from lrg.core.types import Contract, Row

ROOT = Path(__file__).parents[1]
SPLITS = ROOT / "data" / "splits"
MASSIVE = ["examples", "smoke", "offline", "probe1", "probe2", "probe3", "truth"]
EXTERNAL = {"xquad": 100, "bfcl": 100, "wikilingua": 100, "xquad600": 600, "bfcl300": 300, "wikilingua300": 300}
EXTERNAL |= {"xquad_truth": 481, "bfcl_truth": 284, "wikilingua_truth": 1000}
LOCAL = {"wikilingua", "wikilingua300", "wikilingua_truth"}  # CC BY-NC-SA: built locally, never committed


def squad(n):
    paragraphs = [
        {
            "context": "x" * (5000 if i == 0 else 50),
            "qas": [{"id": f"q{i}", "question": f"Câu {i}?", "answers": [{"text": "a"}, {"text": "a"}]}],
        }
        for i in range(n)
    ]
    return {"data": [{"title": "t", "paragraphs": paragraphs}]}


def test_xquad():
    rows, dropped = build.xquad_rows(squad(150))
    assert len(rows) == 100 and dropped == {"too_long": 1}
    assert set(rows[0]) == {"id", "input", "context", "expected", "slices"}
    assert rows[0]["expected"] == ["a"] and "q0" not in {r["id"] for r in rows}


def test_wikilingua():
    def article(i):
        return {"row_idx": i, "row": {"article": {"document": [" ", "d" * 5000, f"Đoạn {i}"], "summary": ["s"] * 3}}}

    rows, dropped = build.wikilingua_rows([article(i) for i in range(120)])
    assert len(rows) == 100 and dropped == {"too_long": 120}
    assert rows[0]["id"].startswith("wl_") and rows[0]["input"].startswith("Đoạn") and rows[0]["expected"] == "s"


def bfcl(i, description="Uses math.hypot.", truth=None):
    function = {
        "name": "math.hypot",
        "description": description,
        "parameters": {
            "type": "dict",
            "properties": {
                "type": {"type": "string"},
                "x": {"type": "float"},
                "p": {"type": "tuple", "items": {"type": "any"}},
            },
            "required": ["x"],
        },
    }
    question = {"id": f"simple_{i}", "question": [[{"role": "user", "content": f"math.hypot {i}"}]]}
    truth = truth or {"x": [4], "p": [[1]], "type": ["", "a"]}
    return question | {"function": [function]}, {"id": f"simple_{i}", "ground_truth": [{"math.hypot": truth}]}


def test_bfcl():
    pairs = [bfcl(i) for i in range(120)]
    pairs[0] = bfcl(0, truth={"x": [{"k": ["v"]}]})  # nested object answers cannot be scored
    pairs[1] = bfcl(1, description="y" * 5000)
    pairs[2][1]["ground_truth"] = [{"hypot": {}}]  # upstream answer under another name
    pairs[3] = bfcl(3, truth={"x": [[{"k": ["v"]}]]})  # the same inside a list
    rows, dropped = build.bfcl_rows([q for q, _ in pairs], [a for _, a in reversed(pairs)])
    assert len(rows) == 100 and dropped == {"nested_answer": 2, "name_mismatch": 1, "too_long": 1}
    row = rows[0]
    function = row["tools"][0]["function"]
    assert function["name"] == row["expected"]["name"] == "math_hypot"
    assert function["description"] == "Uses math_hypot." and row["input"].startswith("math_hypot")
    parameters = function["parameters"]
    assert parameters["type"] == "object" and parameters["properties"]["type"] == {"type": "string"}
    assert parameters["properties"]["x"] == {"type": "number"}
    assert parameters["properties"]["p"] == {"type": "array", "items": {}}


def test_bfcl_parallel_calls_and_several_tools():
    question, answer = bfcl(1)
    fast = {"name": "math.hypot.fast", "description": "", "parameters": {"type": "dict"}}
    message = {"role": "user", "content": "math.hypot.fast then math.hypot"}
    question = question | {"function": [*question["function"], fast], "question": [[message]]}
    answer["ground_truth"].append({"math.hypot.fast": {"x": [5]}})
    unknown = [bfcl(2)[0], {"id": "simple_2", "ground_truth": [{"math.hypot": {}}, {"other": {}}]}]
    rows, dropped = build.bfcl_rows([question, unknown[0]], [answer, unknown[1]], 5, (), ["parallel"])
    assert dropped == {"name_mismatch": 1}
    (row,) = rows
    assert row["input"] == "math_hypot_fast then math_hypot" and row["slices"] == ["parallel"]
    assert [t["function"]["name"] for t in row["tools"]] == ["math_hypot", "math_hypot_fast"]
    assert [c["name"] for c in row["expected"]] == ["math_hypot", "math_hypot_fast"]


def test_a_new_split_leaves_out_inputs_already_used_and_takes_what_exists():
    old, _ = build.xquad_rows(squad(150))
    new, _ = build.xquad_rows(squad(150), 600, build.used_inputs(old))
    assert len(new) == 49 and not {r["id"] for r in old} & {r["id"] for r in new}


def test_output_is_byte_identical_on_rerun():
    pairs = [bfcl(i) for i in range(120)]
    q, a = [q for q, _ in pairs], [a for _, a in pairs]
    assert build.jsonl(build.bfcl_rows(q, a)[0]) == build.jsonl(build.bfcl_rows(q, a)[0])
    assert build.jsonl(build.xquad_rows(squad(150))[0]) == build.jsonl(build.xquad_rows(squad(150))[0])


def load(name):
    path = SPLITS / f"{name}.jsonl"
    if not path.exists():
        assert name in LOCAL, f"{path} is missing"
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


def test_massive_splits_match_the_locked_table():
    table = build.locked((SPLITS / "README.md").read_text(encoding="utf-8"))
    assert set(table) == set(MASSIVE)
    for name in MASSIVE:
        rows = load(name)
        assert (len(rows), build.ids_hash(rows)) == table[name], name


def test_splits_are_disjoint_and_short():
    ids, sentences = [], []
    for name in [*MASSIVE, *EXTERNAL]:
        rows = load(name)
        if not rows:
            continue
        assert name in MASSIVE or len(rows) == EXTERNAL[name]
        assert all(build.size(r) <= build.MAX_CHARS for r in rows)
        ids += [r["id"] for r in rows]
        sentences += [build.data.norm(r["input"]) for r in rows]
    assert len(ids) == len(set(ids)) and len(sentences) == len(set(sentences))


@pytest.mark.parametrize("name", EXTERNAL)
def test_split_matches_its_lock(name):
    assert set(build.LOCKS) == set(EXTERNAL)
    assert build.LOCKS[name] in (SPLITS / "README.md").read_text(encoding="utf-8")
    path = SPLITS / f"{name}.jsonl"
    if not path.exists() and name in LOCAL:
        pytest.skip("not committed; scripts/build_data.py builds it")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == build.LOCKS[name]


def test_wikilingua_is_never_committed():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "data/splits/wikilingua*.jsonl" in ignored


@pytest.mark.parametrize("name, each", [("bfcl300", 75), ("bfcl_truth", 71)])
def test_bfcl_mixes_have_every_category(name, each):
    rows = load(name)
    assert Counter(r["slices"][0] for r in rows) == dict.fromkeys(build.MIX, each)
    for r in rows:
        assert (len(r["tools"]) > 1) == ("multiple" in r["slices"][0])
        assert isinstance(r["expected"], list) == ("parallel" in r["slices"][0])


def test_expected_is_what_the_evaluators_read():
    def contract(family, **options):
        return Contract("c", family, 0.1, 0.05, 100, ("call" if options else "f1",), (), None, None, options, None)

    for r in load("bfcl") + load("bfcl300") + load("bfcl_truth"):
        wanted = r["expected"] if isinstance(r["expected"], list) else [r["expected"]]
        calls = tuple(
            {"name": w["name"], "arguments": {k: v[0] for k, v in w["arguments"].items() if v[0] != ""}} for w in wanted
        )
        row = Row(r["id"], r["input"], "", r["expected"], tool_calls=calls)
        assert evaluate(row, contract("structured", mode="tool_call")).values["call"] == 1, r["id"]
    for r in load("xquad") + load("xquad600") + load("xquad_truth"):
        assert evaluate(Row(r["id"], r["input"], r["expected"][0], r["expected"]), contract("short_text"))


def test_attribution_names_every_source():
    text = (ROOT / "data" / "ATTRIBUTION.md").read_text(encoding="utf-8")
    sections = re.split(r"^## ", text, flags=re.M)[1:]
    assert [s.split()[0] for s in sections] == ["MASSIVE", "XQuAD", "BFCL", "WikiLingua"]
    for section in sections:
        assert "https://" in section and "Licence:" in section and "Changes:" in section
