"""Read the results of kaggle/run.ipynb: uv run python scripts/check_run.py [results.zip]

Copies every finished job to runs/run/files/<contract>/<release>.<split>.jsonl, compares the smoke run of
massive-json/stable with Phase 0, then runs `lrg selftest` for each contract. Exits 1 unless all of it passes.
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

RUNS = ROOT / "runs"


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
    return int(failed)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.exit(main(*(Path(a) for a in sys.argv[1:2])))
