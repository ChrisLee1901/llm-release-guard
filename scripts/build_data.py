"""Build the split files in data/splits. Run: uv run --with pyarrow python scripts/build_data.py

Downloads are untrusted: pinned by revision, cached in runs/data (gitignored), hash-checked, then only parsed as JSON
or Parquet. pyarrow reads WikiLingua; Kaggle's image has it.
"""

import hashlib
import io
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
    "bfcl_multiple.json": (
        BFCL + "BFCL_v3_multiple.json",
        "aef168155ebd74b7ac2401198b201343bc7d16d7a3d7e0d4e6d8ee82c6969b2a",
    ),
    "bfcl_multiple_answers.json": (
        BFCL + "possible_answer/BFCL_v3_multiple.json",
        "244e00ce9395df948bcafc7bee64e8f9c87ef70887587d83cae45b13699f3047",
    ),
    "bfcl_parallel.json": (
        BFCL + "BFCL_v3_parallel.json",
        "fad375d68295776efb63e5aa331dd884f8635e7bb50e05908113c74f14281c3c",
    ),
    "bfcl_parallel_answers.json": (
        BFCL + "possible_answer/BFCL_v3_parallel.json",
        "3af54bf04e5b7640b03a9b6a82440f52474feb24b398f94435fd2b155c7727de",
    ),
    "bfcl_parallel_multiple.json": (
        BFCL + "BFCL_v3_parallel_multiple.json",
        "8863ea8433239f55c5f016154cf0830853c89f693c6ea270396a2fa121960579",
    ),
    "bfcl_parallel_multiple_answers.json": (
        BFCL + "possible_answer/BFCL_v3_parallel_multiple.json",
        "df4d2c16238c1465dc04697c273cf3ab4a450075fcd274e3dc86ad5bf0049b75",
    ),
    "wikilingua.vi.parquet": (
        "https://huggingface.co/datasets/esdurmus/wiki_lingua/resolve/"
        "ea3db3510cbd34d0f8dc612419ae40e4732f3b40/vietnamese/train-00000-of-00001.parquet",
        "d0679307729dd3678ff80e0478bcc0132c4d5285bb92b7d5d3ac95659bb93505",
    ),
}
MIX = ("simple", "multiple", "parallel", "parallel_multiple")  # one tool one call, choice of tools, several calls, both
PER_CATEGORY = {"bfcl300": 75, "bfcl_truth": 71}  # the most that is left of every category
# SHA-256 of every file built here from an outside source; main() writes nothing when one differs
LOCKS = {
    "xquad": "006e0ead8172bcb8c9f0285e9101c9ed792ccda22c2a7402cf33ad3e63cc3799",
    "xquad600": "d20f8c470306f4ebc518a287070324bc7bed80910469136206bff439e6eba4b4",
    "bfcl": "660ecd9a10faf9a62ee0dde2fb3e698ca293618ce8f916876b59c6182a2db07b",
    "bfcl300": "79093709832b3cf4f0f1b02156d4dbf519cb8572b4d3d93d0c76921b04a178df",
    "wikilingua": "430e594c3ad5806f5d2b69c558f38117be7b78fd15864900f1f6dc11280434ad",
    "wikilingua300": "87fe2aad8cf04d4c0700dd5009b5aacbdee6efe8294a199ac314f8145a8c4864",
    "xquad_truth": "91478f743b6dd898105fae7a29948eb53951a7a7b184884ddf5b64e7c38d4aa4",
    "bfcl_truth": "8f112e7c8dedd97805f79ab71bdb2422a25ec51a5bd8de56d78cd2b023de7124",
    "wikilingua_truth": "ca24ddb6b81d1e32f49efdda566552336a1775a63a45c1019bb69a2286238b19",
}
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


def pick(rows, dropped, n=N, used=()):
    """n rows (all, when there are fewer) with distinct inputs that fit the context, seeded, in source order.

    used: normalised inputs of splits that already exist."""
    kept = {}
    for row in rows:
        if size(row) > MAX_CHARS:
            dropped["too_long"] += 1
        elif (key := data.norm(row["input"])) not in used:
            kept.setdefault(key, row)
    kept = list(kept.values())
    chosen = sorted(random.Random(data.SEED).sample(range(len(kept)), min(n, len(kept))))
    return [kept[i] for i in chosen], dict(dropped)


def xquad_rows(squad, n=N, used=()):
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
    return pick(rows, Counter(), n, used)


def wikilingua_rows(records, n=N, used=()):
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
    return pick(rows, dropped, n, used)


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


def bfcl_rows(questions, answers, n=N, used=(), slices=()):
    """`expected` is one call, or a list of calls when the question needs several (parallel calls)."""
    truths = {a["id"]: a["ground_truth"] for a in answers}
    rows, dropped = [], Counter()
    for q in questions:
        ((message,),), functions = q["question"], q["function"]
        calls = [call for truth in truths[q["id"]] for call in truth.items()]
        names = {f["name"] for f in functions}
        if not {name for name, _ in calls} <= names:
            dropped["name_mismatch"] += 1
            continue
        # the evaluator compares whole values; BFCL's {key: [accepted]} objects would never match, in a list either
        values = [v for _, arguments in calls for accepted in arguments.values() for v in accepted]
        if any(isinstance(x, dict) for v in values for x in (v if isinstance(v, list) else [v])):
            dropped["nested_answer"] += 1
            continue
        # one pass, the longest name first: "a.b" must not break "a.b.c"
        pattern = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))

        def rename(node, pattern=pattern):
            text = json.dumps(node, ensure_ascii=False)
            return json.loads(re.sub(pattern, lambda m: m[0].replace(".", "_"), text))

        tools = [rename(f) | {"parameters": schema(f["parameters"])} for f in functions]
        expected = [{"name": name.replace(".", "_"), "arguments": arguments} for name, arguments in calls]
        rows.append(
            {
                "id": q["id"],
                "input": rename(message["content"]),
                "tools": [{"type": "function", "function": f} for f in tools],
                "expected": expected[0] if len(expected) == 1 else expected,
                "slices": list(slices),
            }
        )
    return pick(rows, dropped, n, used)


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
    return blob


def fetch_jsonl(name):
    return [json.loads(line) for line in fetch(name).split(b"\n") if line.strip()]


def fetch_wikilingua():
    import pyarrow.parquet

    table = pyarrow.parquet.read_table(io.BytesIO(fetch("wikilingua.vi.parquet")), columns=["article"])
    return [{"row_idx": i, "row": row} for i, row in enumerate(table.to_pylist())]


def used_inputs(*splits):
    return {data.norm(row["input"]) for rows in splits for row in rows}


def external():
    """({split: rows}, {split: dropped}) of the sets that are not MASSIVE. No two sets of one source share an
    input: the results of the smaller ones are known, and the *_truth sets only label releases as bad or good."""
    others, dropped = {}, {}
    squad = json.loads(fetch("xquad.vi.json"))
    others["xquad"], dropped["xquad"] = xquad_rows(squad)
    others["xquad600"], dropped["xquad600"] = xquad_rows(squad, 600, used_inputs(others["xquad"]))
    used = used_inputs(others["xquad"], others["xquad600"])
    others["xquad_truth"], dropped["xquad_truth"] = xquad_rows(squad, 1000, used)  # all that is left

    simple = [fetch_jsonl(n) for n in ("bfcl_simple.json", "bfcl_answers.json")]
    others["bfcl"], dropped["bfcl"] = bfcl_rows(*simple)
    used = used_inputs(others["bfcl"])
    for split, n in PER_CATEGORY.items():
        others[split] = []
        for name in MIX:
            source = simple if name == "simple" else [fetch_jsonl(f"bfcl_{name}{x}.json") for x in ("", "_answers")]
            rows, dropped[f"{split} {name}"] = bfcl_rows(*source, n, used, [name])
            others[split] += rows
            used |= used_inputs(rows)

    articles = fetch_wikilingua()
    others["wikilingua"], dropped["wikilingua"] = wikilingua_rows(articles[:200])
    rows = wikilingua_rows(articles[200:], 300, used_inputs(others["wikilingua"]))
    others["wikilingua300"], dropped["wikilingua300"] = rows
    rows = wikilingua_rows(articles[200:], 1000, used_inputs(others["wikilingua"], others["wikilingua300"]))
    others["wikilingua_truth"], dropped["wikilingua_truth"] = rows
    return others, dropped


def main():
    table = locked((SPLITS / "README.md").read_text(encoding="utf-8"))
    massive = {name: [data.to_row(r) for r in part] for name, part in data.split(data.fetch()).items()}
    built = {name: (len(rows), ids_hash(rows)) for name, rows in massive.items()}
    if built != table:
        raise SystemExit(f"MASSIVE splits differ from the locked table, nothing written: {built}")

    others, dropped = external()
    digests = {name: hashlib.sha256(jsonl(rows).encode()).hexdigest() for name, rows in others.items()}
    if digests != LOCKS:
        raise SystemExit(f"splits differ from LOCKS, nothing written: {digests}")

    for name, rows in (massive | others).items():
        data.write_text(SPLITS / f"{name}.jsonl", jsonl(rows))
    print({name: len(rows) for name, rows in (massive | others).items()})
    print("dropped:", dropped)


if __name__ == "__main__":
    main()
