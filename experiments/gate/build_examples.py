"""Build the two example pools of the experiment from data/splits/examples.jsonl.

Run: python experiments/gate/build_examples.py. The files are committed: release_id hashes their content.
"""

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED, WRONG = 20261225, 0.3


def pools(rows):
    """{file name: rows}. wrong-labels: 30% of the rows get another intent. old-labels: from before intents were split
    by action, so alarm_set is alarm, and before slots."""
    rng = random.Random(SEED)
    intents = sorted({r["expected"]["intent"] for r in rows})
    wrong, old = [], []
    for r in rows:
        intent = r["expected"]["intent"]
        if rng.random() < WRONG:
            intent = rng.choice([i for i in intents if i != intent])
        wrong.append({"input": r["input"], "expected": {**r["expected"], "intent": intent}})
        old.append({"input": r["input"], "expected": {"intent": r["slices"][0], "slots": {}}})
    return {"wrong-labels": wrong, "old-labels": old}


def main():
    text = (ROOT / "data/splits/examples.jsonl").read_text(encoding="utf-8")
    for name, rows in pools([json.loads(line) for line in text.split("\n") if line]).items():
        out = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        path = ROOT / "experiments/gate/examples" / f"{name}.jsonl"
        path.parent.mkdir(exist_ok=True)
        path.write_text(out, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
