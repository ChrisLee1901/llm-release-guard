"""One release + one row of data -> the request body.

Ported from kaggle/src/experiment.py. Phase 0's numbers hold only for these exact bytes; tests/run/test_prompt.py
compares them with the ids of the Phase 0 run.
"""

import heapq
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from lrg.core.config import ConfigError
from lrg.core.types import Release

# [prompt] keys. user: template of one question, {name} = a field of the row. field: use one key of `expected`.
# tool_prefix: put before every tool name. examples_file: pool to use instead of data/splits/examples.jsonl.
# A typo must not silently switch something off.
PROMPT = {"system", "user", "examples", "examples_file", "schema", "field", "tool_prefix"}


def _grams(text):
    text = f" {unicodedata.normalize('NFC', text).lower()} "
    return Counter(text[i : i + n] for n in (2, 3, 4) for i in range(len(text) - n + 1))


class Examples:
    """Nearest rows by TF-IDF over character 2-4-grams."""

    def __init__(self, rows: list[dict]):
        self.rows, self.cache = rows, {}
        docs = [_grams(r["input"]) for r in rows]
        df = Counter(g for d in docs for g in d)
        self.idf = {g: math.log((1 + len(docs)) / (1 + c)) + 1 for g, c in df.items()}
        self.postings = defaultdict(list)
        for i, d in enumerate(docs):
            length = math.sqrt(sum((c * self.idf[g]) ** 2 for g, c in d.items()))
            for g, c in d.items():
                self.postings[g].append((i, c * self.idf[g] / length))

    def nearest(self, text: str, k: int) -> list[dict]:
        """The k closest rows, the closest last."""
        if (text, k) not in self.cache:  # 60 ms each, and most releases ask for the same rows
            total = Counter()
            for g, c in _grams(text).items():
                for i, weight in self.postings.get(g, ()):
                    total[i] += c * self.idf[g] * weight
            # rounded, so that the last bit of a float cannot change the prompts between Linux and Windows
            best = heapq.nsmallest(k, ((i, round(s, 9)) for i, s in total.items()), key=lambda x: (-x[1], x[0]))
            self.cache[text, k] = [self.rows[i] for i, _ in reversed(best)]
        return self.cache[text, k]


def target(release: Release, row: dict) -> Any:
    """The expected answer in the form this release has to give it."""
    field = release.prompt.get("field")
    return row["expected"][field] if field else row.get("expected")


def _user(release, row):
    template = release.prompt.get("user", "{input}")
    # one pass, so a "{input}" inside the data stays as it is
    return re.sub(r"\{(\w+)\}", lambda m: row[m[1]], template)


def build_messages(release: Release, item: dict, examples: list[dict], root: Path = Path()) -> list[dict]:
    """The labels go in the system message, the examples and the question in the user message: the cache is reused."""
    system = (root / release.prompt["system"]).read_text(encoding="utf-8").rstrip("\n")
    shots = [f"{_user(release, r)} {json.dumps(target(release, r), ensure_ascii=False)}\n\n" for r in examples]
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "".join(shots) + _user(release, item)},
    ]


def build_request(release: Release, item: dict, examples: Examples | None, root: Path = Path()) -> dict[str, Any]:
    prompt = release.prompt
    if unknown := sorted(set(prompt) - PROMPT):
        raise ConfigError(f"khoá lạ trong prompt: {', '.join(unknown)}")
    k = prompt.get("examples", 0)
    if k and examples is None:
        raise ConfigError("prompt.examples > 0 cần tập ví dụ")
    shots = examples.nearest(item["input"], k) if k and examples else []
    body = {
        "messages": build_messages(release, item, shots, root),
        "max_tokens": 256,
        "temperature": 0,
        "presence_penalty": 0,
        "seed": 0,
        "chat_template_kwargs": {"enable_thinking": False},
        **release.sampling,
    }
    if "schema" in prompt:
        schema = json.loads((root / prompt["schema"]).read_text(encoding="utf-8"))
        # llama-server ignores the name; it stays "massive" so that the body is the one Phase 0 sent
        wrapper = {"name": "massive", "strict": True, "schema": schema}
        body["response_format"] = {"type": "json_schema", "json_schema": wrapper}
    if "tools" in item:
        prefix = prompt.get("tool_prefix", "")
        body["tools"] = [
            {**t, "function": {**t["function"], "name": prefix + t["function"]["name"]}} for t in item["tools"]
        ]
    return body
