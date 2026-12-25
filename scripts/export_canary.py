"""Write the canary timeline of the web demo from a real run: uv run python scripts/export_canary.py [results.zip]

The two canaries of docs/adr/0004-canary.md. Numbers only. The controller stores no scores at a look without a
conclusion, so the means there come from the recorded probe answers; the last look must give the recorded means again.
"""

import json
import sys
import zipfile
from datetime import datetime
from math import isclose
from pathlib import Path
from statistics import fmean

import export_replay  # also puts kaggle/src on sys.path

from lrg.core.config import load_contract
from lrg.core.gate import score_pairs
from lrg.core.io import pair, read_rows
from lrg.run.runner import load_split

ROOT = export_replay.ROOT
CONTRACT = "massive-json"
# name in the archive -> title, change
CANARIES = {
    "rerun": (
        ("Bản giống hệt", "Identical release"),
        (
            "Chỉ đổi tên. Model, prompt và tham số giống hệt bản cũ, nên bản này phải được phát hành.",
            "Only the name differs. Model, prompt and settings are those of the stable release, so it should ship.",
        ),
    ),
    "bad-half-labels": (
        ("Mất nửa số nhãn", "Half of the labels gone"),
        (
            "Prompt và schema chỉ còn 30 trong 60 ý định, bỏ ví dụ truy hồi.",
            "Prompt and schema keep only 30 of the 60 intents; retrieved examples removed.",
        ),
    ),
}


def _scores(contract, probes, ids):
    sides = []
    for side in ("stable", "canary"):
        rows = {r["id"]: r for r in probes[side]}
        sides.append(read_rows("\n".join(json.dumps(rows[i], ensure_ascii=False) for i in ids)))
    scored = score_pairs(contract, pair(*sides))
    return [
        {
            "name": m,
            "stable": fmean(p.stable.values[m] for p in scored),
            "candidate": fmean(p.candidate.values[m] for p in scored),
        }
        for m in contract.primary
    ]


def timeline(events, probes, splits):
    """(steps of one rollout, metrics of its last look). splits: the row ids of each look."""
    contract = load_contract(ROOT / "contracts" / f"{CONTRACT}.toml")
    start = datetime.fromisoformat(events[0]["at"])
    steps, metrics = [], []
    for e in events[1:]:
        kind, data = e["kind"], e["data"]
        step: dict = {"at_s": round((datetime.fromisoformat(e["at"]) - start).total_seconds(), 3), "kind": kind}
        if kind == "live_check":
            continue
        elif kind == "advance":
            step |= {"kind": "weight", "weight": data["weight"]}
        elif kind == "look":
            scores = _scores(contract, probes, [i for split in splits[: data["look"]] for i in split])
            metrics = data["metrics"]
            for s in scores:
                for m in metrics:
                    if m["name"] == s["name"] and not all(isclose(m[k], s[k]) for k in ("stable", "candidate")):
                        raise ValueError(f"{s['name']}: điểm tính lại khác bản ghi")
            step |= {"look": data["look"], "n": data["n"], "decision": data["decision"], "scores": scores}
        elif kind == "finish":
            step |= {"decision": data["outcome"], "reasons": data["reasons"]}
        elif kind == "rollback_check":
            step |= {"verified": data["verified"], "answers": len(data["releases"]), "seconds": data["seconds"]}
        else:
            raise ValueError(f"trang web chưa hiện được sự kiện {kind}")
        steps.append(step)
    return steps, metrics


def main(archive=None, out=export_replay.OUT / "canary.json"):
    splits = [[row["id"] for row in load_split(f"probe{look}", ROOT)] for look in (1, 2, 3)]
    rollouts = []
    with zipfile.ZipFile(archive or ROOT / "runs/canary/a/results.zip") as z:
        env = json.loads(z.read("env.json"))
        recorded_at = json.loads(z.read("out/rerun.summary.json"))["date_utc"][:10]
        for name, (title, change) in CANARIES.items():
            summary, events, probes = (
                json.loads(z.read(f"out/{name}.{part}.json")) for part in ("summary", "events", "probes")
            )
            if summary["traffic"]["label"] != "simulated":
                raise ValueError("trang web ghi traffic mô phỏng, bản ghi thì không")
            steps, metrics = timeline(events, probes, splits)
            rollouts.append(
                {
                    "id": name,
                    "title": dict(zip(("vi", "en"), title, strict=True)),
                    "change": dict(zip(("vi", "en"), change, strict=True)),
                    "model": {k: summary["releases"][s]["model"]["file"]
                              for k, s in (("stable", "stable"), ("candidate", "canary"))},
                    "decision": summary["decision"],
                    "reasons": summary["reasons"],
                    "requests": {k: summary["traffic"][k] for k in ("sent", "failed")},
                    "steps": steps,
                    "metrics": metrics,
                }
            )  # fmt: skip
    record = {
        "schema": 1,
        "contract": CONTRACT,
        "recorded_at": recorded_at,
        "hardware": export_replay.hardware(env),
        "traffic": "simulated",
        "rollouts": rollouts,
    }
    export_replay._write(out, record)


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:2]))
