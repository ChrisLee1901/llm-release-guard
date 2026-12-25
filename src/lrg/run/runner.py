"""Run one release over one split: a JSONL file that `lrg gate` reads, resumable row by row."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from lrg.core.config import release_id
from lrg.core.types import Release
from lrg.run.client import TIMEOUT, WARM_UP, chat
from lrg.run.prompt import Examples, build_request, target


@dataclass(frozen=True)
class RunSummary:
    release_id: str
    total: int
    called: int
    errors: int


def _load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


def load_split(name: str, root: Path = Path()) -> list[dict]:
    return _load(root / "data" / "splits" / f"{name}.jsonl")


@cache  # building one takes seconds, and most releases share a pool
def _pool(path):
    return Examples(_load(path))


def load_examples(release: Release, root: Path = Path()) -> Examples | None:
    """The pool this release takes its examples from; None when its prompt has none."""
    if not release.prompt.get("examples"):
        return None
    return _pool((root / release.prompt.get("examples_file", "data/splits/examples.jsonl")).resolve())


def result_row(release: Release, rid: str, item: dict, reply: dict[str, Any]) -> dict[str, Any]:
    data = {"id": item["id"], "input": item["input"], "expected": target(release, item), "slices": item["slices"]}
    return {**data, **reply, "release_id": rid}


def _line(row):
    return json.dumps(row, ensure_ascii=False).encode() + b"\n"


def _resume(out, rid, ids):
    """Keep the good rows of an earlier run; a line cut in half and rows with an error run again."""
    if not out.exists():
        return set()
    # text after the last newline was never fully written
    rows = [json.loads(line) for line in out.read_bytes().split(b"\n")[:-1]]
    if any(r.get("release_id") != rid for r in rows):
        raise ValueError(f"{out} là của release_id khác, không ghi tiếp {rid}")
    if any(r["id"] not in ids for r in rows):
        raise ValueError(f"{out} có id không thuộc phần dữ liệu này")
    rows = [r for r in rows if not r.get("error")]
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(b"".join(map(_line, rows)))
    tmp.replace(out)
    return {r["id"] for r in rows}


def run_split(
    release: Release,
    items: Sequence[dict],
    base_url: str,
    out: Path,
    *,
    root: Path = Path(),
    timeout: float = TIMEOUT,
) -> RunSummary:
    rid = release_id(release, root)
    out.parent.mkdir(parents=True, exist_ok=True)
    have = _resume(out, rid, {i["id"] for i in items})
    todo = [i for i in items if i["id"] not in have]
    examples = load_examples(release, root) if todo else None
    errors = 0
    if todo:  # the server may be new: fill its cache with the shared prefix, so the first latency is like the others
        chat(base_url, build_request(release, items[0], examples, root), max(timeout, WARM_UP))
    with out.open("ab") as f:
        for item in todo:
            reply = chat(base_url, build_request(release, item, examples, root), timeout)
            errors += "error" in reply
            f.write(_line(result_row(release, rid, item, reply)))
            f.flush()
    return RunSummary(rid, len(items), len(todo), errors)
