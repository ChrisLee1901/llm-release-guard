"""Recompute the Phase 0 table from the raw rows: python scripts/analyze_phase0.py [results.zip] [table.md]

Without arguments: the latest session in runs/phase0, written to runs/phase0/table.md.
It runs the same experiment() as the notebook, but every answer comes from the downloaded files.
"""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kaggle" / "src"))

import experiment  # noqa: E402
from session import parse  # noqa: E402


def analyze(path):
    """(report, markdown, open jobs)"""
    unfinished = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        env = json.loads(z.read("env.json"))
        day = "{}-{:02}-{:02}".format(*z.getinfo("env.json").date_time)

        def run(jobs, together=False):
            out = []
            for job in jobs:
                name, mark = f"out/{job['id']}.jsonl", f"out/{job['id']}.done"
                raw = z.read(name) if name in names else b""
                if mark not in names or json.loads(z.read(mark))["sha256"] != hashlib.sha256(raw).hexdigest():
                    unfinished.append(job["id"])
                out.append({r["id"]: r for r in parse(raw)})
            return out

        report = experiment.experiment(run)
    head = [f"Tính lại từ `{Path(path).name}`, phiên chạy {day}. GPU: {'; '.join(env['gpus'])}. llama.cpp {env['llama_cpp']}, "
            f"notebook {env['build']}.\n"]
    if unfinished:
        head.append(f"**CHƯA ĐỦ DỮ LIỆU, kết luận chưa dùng được:** {len(unfinished)} việc chưa xong: {', '.join(unfinished)}\n")
    return report, "\n".join([*head, experiment.markdown(report)]), unfinished


def latest():
    found = [(json.loads(p.read_text(encoding="utf-8"))["session"], p.parent) for p in ROOT.glob("runs/phase0/*/progress.json")]
    if not found:
        raise SystemExit("no results in runs/phase0, run scripts/kaggle_run.py phase0 first")
    return max(found)[1] / "results.zip"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else latest()
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "runs" / "phase0" / "table.md"
    _, text, unfinished = analyze(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    sys.exit(1 if unfinished else 0)
