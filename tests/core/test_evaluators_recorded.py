"""Scores of committed rows, pinned before Task 8.2: a new check must be opt-in and leave these alone."""

import hashlib
import json
from pathlib import Path

from lrg.core.config import load_contract
from lrg.core.evaluators import evaluate
from lrg.core.io import read_rows
from lrg.core.types import Row

ROOT = Path(__file__).parents[2]
PINNED = "dcbf816f2993f3f9897cd490ec7ecc217464a9231001155effed365974d411e7"


def scored():
    def load(path):
        return load_contract(ROOT / path)

    for path, contract in [
        *((p, load("contracts/massive-json.toml")) for p in sorted((ROOT / "web/public/samples").glob("*.jsonl"))),
        *((p, load("examples/contract.toml")) for p in sorted((ROOT / "examples").glob("*.jsonl"))),
    ]:
        for row in read_rows(path.read_text(encoding="utf-8")):
            yield evaluate(row, contract)
    # the other contracts have no committed rows: the failure cases of the replay records stand in
    for path in sorted((ROOT / "web/public/data").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        for i, f in enumerate(record.get("failures", [])):
            contract = load(f"contracts/{record['contract']}.toml")
            for side in ("stable", "candidate"):
                calls = contract.options.get("mode") == "tool_call" and f[side].startswith("[")
                output, tool_calls = ("", tuple(json.loads(f[side]))) if calls else (f[side], ())
                yield evaluate(Row(f"{path.stem}{i}{side}", f["input"], output, f["expected"], tool_calls), contract)


def test_recorded_scores_do_not_change():
    lines = [repr(score) for score in scored()]
    assert len(lines) > 1000
    assert hashlib.sha256("\n".join(lines).encode()).hexdigest() == PINNED
