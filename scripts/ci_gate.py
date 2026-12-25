"""The model gate of a PR: run `lrg gate`, turn its answer into pass or fail, write the job summary.

model-gate.yml runs this file from the base branch, so a PR cannot relax it. Anything unexpected fails.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from math import ceil
from pathlib import Path
from statistics import median

from lrg.core.config import load_contract, load_release
from lrg.core.io import read_rows

CONTRACT = Path("contracts/ci-massive.toml")
RELEASE = "releases/ci/stable.toml"
EXAMPLES = "data/splits/examples.jsonl"
FOLDERS = ("prompts", "releases", "contracts")
LIMIT = (
    "Cổng CI chỉ chạy 100 câu nên chỉ đáng tin với lỗi từ khoảng 15 điểm trở lên. Theo mô phỏng, khi 20-30% số câu "
    "đổi kết quả, lỗi 15 điểm bị chặn 81-96% số lần, lỗi 10 điểm chỉ 46-65%. "
    "Lỗi nhỏ hơn do cổng 600 câu trên Kaggle lo."
)


def conclude(code: int, verdict: dict | None, margin: float) -> tuple[bool, str]:
    """(may the PR pass, why), from the exit code of `lrg gate` and its verdict."""
    match code, (verdict or {}).get("decision"):
        case 0, "PROMOTE":
            return True, "XANH: bản trong PR không tệ hơn nhánh gốc quá mức cho phép."
        case 1, "ROLLBACK":
            return False, "ĐỎ: bản trong PR tệ hơn nhánh gốc."
        case 2, "PAUSE":
            return False, "ĐỎ: hạ tầng lỗi, chưa kiểm được gì. Chạy lại job."
        case 2, "HOLD":
            assert verdict
            stable = {m["name"]: m["stable"] for m in verdict["metrics"]}
            named = [r.partition(":")[::2] for r in verdict["reasons"]]
            # a base that fails nearly every row cannot get worse, so that HOLD says nothing about the PR
            if named and all(kind == "inconclusive" and stable[metric] > margin for kind, metric in named):
                return True, "XANH KÈM CẢNH BÁO: 100 câu chưa đủ để loại trừ một lỗi nhỏ (`HOLD`)."
            return False, "ĐỎ: `HOLD` vì thiếu bằng chứng, chưa kiểm được gì."
    return False, f"ĐỎ: không có kết luận hợp lệ (mã thoát {code})."


def unwatched(pr: Path) -> list[str]:
    """Files the CI release reads from a place model-gate.yml does not watch: a later PR could change them unseen."""
    prompt, root = load_release(pr / RELEASE).prompt, pr.resolve()
    allowed = [root / folder for folder in (*FOLDERS, "data/splits")]
    read = [RELEASE, EXAMPLES, *(prompt[key] for key in ("system", "schema", "examples_file") if key in prompt)]
    return [name for name in read if not any((root / name).resolve().is_relative_to(a) for a in allowed)]


def not_run(pr: Path) -> int:
    """How many changed releases, prompts and contracts had no part in this comparison."""
    command = ["git", "diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD", "--", *FOLDERS]
    changed = subprocess.run(command, cwd=pr, check=True, capture_output=True, encoding="utf-8").stdout.split("\0")
    prompt = load_release(pr / RELEASE).prompt
    return len(set(changed) - {"", RELEASE, prompt.get("system"), prompt.get("schema")})


def speed(name: str, path: Path) -> str:
    rows = read_rows(path.read_text(encoding="utf-8"))
    times = sorted(r.latency_ms for r in rows if r.latency_ms is not None) or [0.0]
    p95 = times[ceil(0.95 * len(times)) - 1]
    errors = sum(r.error is not None for r in rows)
    return f"{name}: {len(rows)} câu, {errors} lỗi, độ trễ giữa {median(times):.0f} ms, p95 {p95:.0f} ms."


def same_release(*paths: Path) -> bool:
    ids = {json.loads(x)["release_id"] for p in paths for x in p.read_text(encoding="utf-8").split("\n") if x}
    return len(ids) == 1


def run_gate(contract: Path, stable: Path, candidate: Path) -> tuple[int, dict | None, str]:
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "verdict.json"
        command = ["lrg", "gate", "--contract", contract, "--stable", stable, "--candidate", candidate, "--json", out]
        done = subprocess.run(command, stdout=subprocess.PIPE, encoding="utf-8")
        try:
            verdict = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            verdict = None
    return done.returncode, verdict if isinstance(verdict, dict) else None, done.stdout


def check(stable: Path, candidate: Path, pr: Path, bootstrap: bool) -> tuple[bool, str]:
    """(may the PR pass, the report). File names from the PR stay out of the report."""
    code, verdict, details = run_gate(CONTRACT, stable, candidate)
    ok, message = conclude(code, verdict, load_contract(CONTRACT).margin)
    if unwatched(pr):
        ok, message = False, f"ĐỎ: bản CI đọc file nằm ngoài {', '.join(FOLDERS)} và data/splits."
    notes = [message, LIMIT]
    if code != 3:
        notes += [speed("Nhánh gốc", stable), speed("PR", candidate)]
        if bootstrap:
            notes.append("Nhánh gốc chưa có bản phát hành CI: bản trong PR được so với **chính nó**.")
        elif same_release(stable, candidate):
            notes.append("Bản phát hành CI không đổi, chỉ kiểm code chạy.")
    if count := not_run(pr):
        notes.append(f"PR đổi {count} file trong {', '.join(FOLDERS)} mà CI **không** chạy model để kiểm.")
    return ok, "## Cổng model\n\n" + "".join(f"- {n}\n" for n in notes) + "\n" + details


def main() -> None:
    parser = argparse.ArgumentParser()
    for flag in ("stable", "candidate", "pr"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--bootstrap", action="store_true", help="the base branch has no CI release yet")
    args = parser.parse_args()
    ok, report = check(args.stable, args.candidate, args.pr, args.bootstrap)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write(report)
    if ok and "CẢNH BÁO" in report.split("\n")[2]:
        print("::warning title=model gate::HOLD: 100 rows cannot rule out a small regression. See the job summary.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
