"""Build the split files in data/splits (stdlib only). Run: python scripts/build_data.py

Downloads are untrusted: cached in runs/data (gitignored), hash-checked and only parsed as JSON.
"""

import hashlib
import json
import random
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kaggle" / "src"))

import data  # noqa: E402  (the Phase 0 MASSIVE code, reused so the splits cannot drift)

SPLITS = ROOT / "data" / "splits"
CACHE = ROOT / "runs" / "data"
N = 100
MAX_CHARS = 4000  # longer inputs overflow -c 4096 and would be counted as model errors

XQUAD = "https://raw.githubusercontent.com/google-deepmind/xquad/7d30520c717524000f0d9d2f9c10a069acd9d285/"
BFCL = (
    "https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/resolve/"
    "61fc0608cfd831fcfbbaa676ebdfef0ed963eeda/"
)
FILES = {
    "xquad.vi.json": (XQUAD + "xquad.vi.json", "f619a1eb11fb42d3ab0834259e488a65f585447ef6154437bfb7199d85161a04"),
    "bfcl_simple.json": (
        BFCL + "BFCL_v3_simple.json",
        "fbc37b2ad252bf9af985582e0e07b456173fe627d957491472ea9cef5fb83158",
    ),
    "bfcl_answers.json": (
        BFCL + "possible_answer/BFCL_v3_simple.json",
        "2911a2bc00df82c4f999ffa64fedb0164cb88e96212ffa5972087eb91fd496ee",
    ),
}
# The rows API cannot pin a revision, so the built file is locked instead.
WIKILINGUA_API = (
    "https://datasets-server.huggingface.co/rows?dataset=esdurmus/wiki_lingua&config=vietnamese&split=train&length=100"
)
WIKILINGUA_SHA256 = "430e594c3ad5806f5d2b69c558f38117be7b78fd15864900f1f6dc11280434ad"
TYPES = {"dict": "object", "float": "number", "tuple": "array"}


def size(row):
    tools = json.dumps(row["tools"], ensure_ascii=False) if "tools" in row else ""
    return len(row["input"]) + len(row.get("context", "")) + len(tools)


def jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def ids_hash(rows):
    return hashlib.sha256("\n".join(r["id"] for r in rows).encode()).hexdigest()[:16]


def locked(readme):
    found = re.findall(r"^\| `(\w+)` \| (\d+) \| `([0-9a-f]{16})` \|$", readme, re.M)
    return {name: (int(n), digest) for name, n, digest in found}


def pick(rows, dropped):
    """N rows with distinct inputs that fit the context, seeded, in source order."""
    kept = {}
    for row in rows:
        if size(row) > MAX_CHARS:
            dropped["too_long"] += 1
        else:
            kept.setdefault(data.norm(row["input"]), row)
    kept = list(kept.values())
    chosen = sorted(random.Random(data.SEED).sample(range(len(kept)), N))
    return [kept[i] for i in chosen], dict(dropped)


def xquad_rows(squad):
    rows = [
        {
            "id": qa["id"],
            "input": qa["question"],
            "context": paragraph["context"],
            "expected": list(dict.fromkeys(a["text"] for a in qa["answers"])),
            "slices": [],
        }
        for article in squad["data"]
        for paragraph in article["paragraphs"]
        for qa in paragraph["qas"]
    ]
    return pick(rows, Counter())


def wikilingua_rows(records):
    """One section per article: the first non-empty one that fits."""
    rows, dropped = [], Counter()
    for record in records:
        article = record["row"]["article"]
        for i, (document, summary) in enumerate(zip(article["document"], article["summary"], strict=True)):
            document, summary = document.strip(), summary.strip()
            if len(document) > MAX_CHARS:
                dropped["too_long"] += 1
            elif document and summary:
                row_id = f"wl_{record['row_idx']}_{i}"
                rows.append({"id": row_id, "input": document, "expected": summary, "slices": []})
                break
    return pick(rows, dropped)


def schema(node):
    """BFCL's Python-style type names to JSON Schema; a property that is itself called "type" is left alone."""
    if isinstance(node, list):
        return [schema(v) for v in node]
    if not isinstance(node, dict):
        return node
    out = {k: schema(v) for k, v in node.items() if not (k == "type" and v == "any")}
    if isinstance(out.get("type"), str):
        out["type"] = TYPES.get(out["type"], out["type"])
    return out


def bfcl_rows(questions, answers):
    truths = {a["id"]: a["ground_truth"] for a in answers}
    rows, dropped = [], Counter()
    for q in questions:
        ((message,),), (function,), (truth,) = q["question"], q["function"], truths[q["id"]]
        ((name, arguments),) = truth.items()
        if name != function["name"]:
            dropped["name_mismatch"] += 1
            continue
        # the evaluator compares whole values; BFCL's {key: [accepted]} objects would never match, in a list either
        values = [v for accepted in arguments.values() for v in accepted]
        if any(isinstance(x, dict) for v in values for x in (v if isinstance(v, list) else [v])):
            dropped["nested_answer"] += 1
            continue
        safe = name.replace(".", "_")

        def rename(node, old=name, new=safe):
            return json.loads(json.dumps(node, ensure_ascii=False).replace(old, new))

        function = rename(function) | {"parameters": schema(function["parameters"])}
        rows.append(
            {
                "id": q["id"],
                "input": rename(message["content"]),
                "tools": [{"type": "function", "function": function}],
                "expected": {"name": safe, "arguments": arguments},
                "slices": [],
            }
        )
    return pick(rows, dropped)


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lrg-build-data"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def fetch(name):
    url, sha256 = FILES[name]
    path = CACHE / name
    blob = path.read_bytes() if path.exists() else get(url)
    if (digest := hashlib.sha256(blob).hexdigest()) != sha256:
        raise SystemExit(f"SHA-256 mismatch for {name}: {digest}")
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    return blob.decode("utf-8")


def main():
    table = locked((SPLITS / "README.md").read_text(encoding="utf-8"))
    massive = {name: [data.to_row(r) for r in part] for name, part in data.split(data.fetch()).items()}
    built = {name: (len(rows), ids_hash(rows)) for name, rows in massive.items()}
    if built != table:
        raise SystemExit(f"MASSIVE splits differ from the locked table, nothing written: {built}")

    dropped = {}
    others = {}
    others["xquad"], dropped["xquad"] = xquad_rows(json.loads(fetch("xquad.vi.json")))
    questions, answers = (
        [json.loads(line) for line in fetch(n).split("\n") if line.strip()]
        for n in ("bfcl_simple.json", "bfcl_answers.json")
    )
    others["bfcl"], dropped["bfcl"] = bfcl_rows(questions, answers)
    records = [r for offset in (0, 100) for r in json.loads(get(f"{WIKILINGUA_API}&offset={offset}"))["rows"]]
    others["wikilingua"], dropped["wikilingua"] = wikilingua_rows(records)
    if (digest := hashlib.sha256(jsonl(others["wikilingua"]).encode()).hexdigest()) != WIKILINGUA_SHA256:
        raise SystemExit(f"WikiLingua changed upstream, nothing written: {digest}")

    for name, rows in (massive | others).items():
        data.write_text(SPLITS / f"{name}.jsonl", jsonl(rows))
    print({name: len(rows) for name, rows in (massive | others).items()})
    print("dropped:", dropped)


if __name__ == "__main__":
    main()
