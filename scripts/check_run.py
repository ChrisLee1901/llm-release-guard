"""Read the results of kaggle/run.ipynb: uv run python scripts/check_run.py [results.zip]

Copies every finished job to runs/run/files/<contract>/<release>.<split>.jsonl, compares the smoke run of
massive-json/stable with Phase 0, runs `lrg selftest` for each contract, then prints what the gate says about every
other release. Exits 1 unless the first three pass; a missed release is a result to report (ADR 0007), not a failure.
"""

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "kaggle" / "src")]

import run  # noqa: E402

from lrg import cli  # noqa: E402
from lrg.core.config import load_contract  # noqa: E402
from lrg.core.gate import decide  # noqa: E402
from lrg.core.io import pair, read_rows  # noqa: E402

RUNS = ROOT / "runs"
# what a decision means for a release made to be bad, or to be harmless (docs/adr/0007-phase8-preregistration.md)
OUTCOME = {
    ("bad", "ROLLBACK"): "bắt được",
    ("bad", "PROMOTE"): "BỎ SÓT",
    ("good", "PROMOTE"): "cho qua đúng",
    ("good", "ROLLBACK"): "CHẶN NHẦM",
}


def newest(folder):
    """Each session's output holds everything before it, so the last session is enough."""
    sessions = [
        (json.loads(p.read_text(encoding="utf-8"))["session"], p.parent) for p in folder.glob("[ab]/progress.json")
    ]
    if not sessions:
        raise SystemExit(f"chưa có kết quả trong {folder}, chạy scripts/kaggle_run.py run trước")
    return max(sessions)[1] / "results.zip"


def extract(archive, jobs, folder):
    """{(release path, part): file}. The ids are computed here from the local files, so a match proves same requests."""
    files = {}
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        for job in jobs:
            if f"out/{job.id}.done" not in names:
                print(f"THIẾU {job.spec['release']} {run.part(job.spec)} ({job.id})")
                continue
            path = folder / job.release.contract / f"{job.release.name}.{run.part(job.spec)}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(f"out/{job.id}.jsonl"))
            files[job.spec["release"], run.part(job.spec)] = path
    return files


def selftest(contract, files):
    """Exit code of `lrg selftest` for one contract, on the split that has a rerun."""
    bad = load_contract(ROOT / contract).known_bad
    stable = f"releases/{Path(contract).stem}/stable.toml"
    split = next((p.removesuffix("-rerun") for r, p in files if r == stable and p.endswith("-rerun")), "")
    paths = [files.get(key) for key in ((stable, split), (stable, f"{split}-rerun"), (bad, split))]
    if None in paths:
        print("selftest: thiếu file kết quả")
        return 1
    args = [
        f"--contract={ROOT / contract}",
        *(f"--{k}={p}" for k, p in zip(("stable", "rerun", "bad"), paths, strict=True)),
    ]
    print("lrg selftest", *args)
    try:
        cli.main(["selftest", *args])
    except SystemExit as e:
        return e.code
    return 3


def _said(row):
    # llama-server gives every tool call a new random id
    return row.output, row.error, [{k: v for k, v in call.items() if k != "id"} for call in row.tool_calls]


def compare(files):
    """One line per release and split against the stable release: decision, outcome, rows with the same output."""
    lines = []
    for (release, split), path in files.items():
        folder, name = release.split("/")[1:]
        kind = name.split("-")[0]
        stable = files.get((f"releases/{folder}/stable.toml", split))
        if kind not in ("good", "bad") or stable is None:
            continue
        pairs = pair(*(read_rows(p.read_text(encoding="utf-8")) for p in (stable, path)))
        verdict = decide(load_contract(ROOT / f"contracts/{folder}.toml"), pairs, stable_id="s", candidate_id="c")
        same = sum(_said(s) == _said(c) for s, c in pairs)
        outcome = OUTCOME.get((kind, verdict.decision), "giữ lại")
        if kind == "good" and same == len(pairs) and verdict.decision != "ROLLBACK":
            outcome = "không thử được gì (output giống hệt)"
        metrics = ", ".join(f"{m.name} {m.delta:+.3f} [{m.low:+.3f}; {m.high:+.3f}]" for m in verdict.metrics)
        lines.append(
            f"{folder}/{name.removesuffix('.toml')} {split}: {verdict.decision} ({', '.join(verdict.reasons)}), "
            f"{outcome}; giống bản cũ {same}/{len(pairs)}; {metrics}"
        )
    return lines


def main(archive=None, folder=RUNS / "run" / "files", specs=None):
    jobs = run.plan(specs or run.load_jobs(ROOT), ROOT)
    files = extract(archive or newest(RUNS / "run"), jobs, folder)
    failed = len(files) < len(jobs)
    smoke = files.get(("releases/massive-json/stable.toml", "smoke"))
    if smoke:
        rows = [json.loads(line) for line in smoke.read_text(encoding="utf-8").split("\n") if line]
        wrong = run.phase0_differences(rows, ROOT)
        expected = json.loads((ROOT / "kaggle" / "phase0_smoke.json").read_text(encoding="utf-8"))
        got = {r["id"]: r for r in rows}
        for i in wrong[:10]:
            print(f"KHÁC PHASE 0, id {i}:\n  cũ:  {expected.get(i)!r}\n  mới: {got.get(i, {}).get('output')!r}")
        print(f"Phase 0: {len(expected) - len(wrong)}/{len(expected)} output giống")
        failed |= bool(wrong)
    else:
        failed = True
    for name in sorted({j.release.contract for j in jobs}):
        print(f"\n== {name}")
        failed |= selftest(f"contracts/{name}.toml", files) != 0
    print("\n== So từng bản với bản cũ", *compare(files), sep="\n")
    return int(failed)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.exit(main(*(Path(a) for a in sys.argv[1:2])))
