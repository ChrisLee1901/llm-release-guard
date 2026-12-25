"""Write the replay records and sample files of the web demo from a real run:
uv run python scripts/export_replay.py [results.zip]

The eight cases and the reserve rule were fixed in docs/adr/0003-contracts.md before any result. The verdict
of each record is what the gate says; nothing here can change it. The archive is the one of the v0.1 session: a later
one holds the same rows but another date and environment.
"""

import json
import sys
import zipfile
from dataclasses import asdict
from datetime import date
from pathlib import Path

import check_run  # also puts kaggle/src on sys.path
import run

from lrg.core.config import load_contract, load_release
from lrg.core.gate import decide, find_failures
from lrg.core.io import pair, read_rows

ROOT = check_run.ROOT
OUT = ROOT / "web" / "public" / "data"
MAX_FAILURES = 20
SAMPLES = ROOT / "web" / "public" / "samples"
# file name -> (release, split): what the "try it" page offers, all massive-json (MASSIVE, CC BY 4.0)
SAMPLE_FILES = {
    "stable": ("stable", "offline"),
    "good-reworded": ("good-reworded", "offline"),
    "no-calendar": ("bad-calendar", "offline"),
    "stable-100": ("stable", "smoke"),
    "wrong-template-100": ("bad-wrong-template", "smoke"),
}
SAMPLE_KEYS = ("id", "input", "expected", "slices", "output", "finish_reason", "latency_ms", "completion_tokens")
NO_TEXT = {"summary-free"}  # CC BY-NC-SA source text: publish numbers only

# (id, contract, candidate release, split, decision the case is meant to show, reserve id or None, title, change)
CASES = [
    (
        "massive-intent-half-labels",
        "massive-intent",
        "bad-half-labels",
        "offline",
        "ROLLBACK",
        None,
        ("Mất nửa số nhãn", "Half of the labels gone"),
        (
            "Prompt và schema chỉ còn 30 trong 60 ý định, bỏ ví dụ truy hồi.",
            "Prompt and schema keep only 30 of the 60 intents; retrieved examples removed.",
        ),
    ),
    (
        "tool-call-renamed-tool",
        "tool-call",
        "bad-renamed-tool",
        "bfcl",
        "ROLLBACK",
        None,
        ("Đổi tên công cụ", "Renamed tool"),
        (
            "Tên công cụ gửi cho model có thêm tiền tố new_, ứng dụng không biết tên đó.",
            "The tool names sent to the model get a new_ prefix that the application does not know.",
        ),
    ),
    (
        "qa-short-no-context",
        "qa-short",
        "bad-no-context",
        "xquad",
        "ROLLBACK",
        None,
        ("Quên đưa đoạn văn", "Passage left out"),
        ("Đoạn văn không còn nằm trong prompt.", "The passage is no longer part of the prompt."),
    ),
    (
        "summary-free-16-tokens",
        "summary-free",
        "bad-16-tokens",
        "wikilingua",
        "ROLLBACK",
        None,
        ("Tóm tắt bị cắt cụt", "Summaries cut short"),
        (
            "max_tokens giảm từ 256 xuống 16. Không hiện văn bản vì giấy phép của nguồn (CC BY-NC-SA).",
            "max_tokens lowered from 256 to 16. No text shown because of the source licence (CC BY-NC-SA).",
        ),
    ),
    (
        "massive-json-good-reworded",
        "massive-json",
        "good-reworded",
        "offline",
        "PROMOTE",
        (
            "massive-json-good-better-quant",
            "good-better-quant",
            "offline",
            ("Bản nén ít hơn", "Less compressed file"),
            ("Đổi sang file Q8_K_XL của cùng model.", "Switches to the Q8_K_XL file of the same model."),
        ),
        ("Viết lại prompt", "Reworded prompt"),
        ("Cùng chỉ dẫn, viết bằng lời khác.", "The same instructions in other words."),
    ),
    (
        "massive-json-q2",
        "massive-json",
        "bad-q2",
        "offline",
        "ROLLBACK",
        None,
        ("Nén còn 2 bit", "Compressed to 2 bits"),
        ("Đổi file model Q8_0 sang UD-Q2_K_XL.", "The Q8_0 model file is replaced by UD-Q2_K_XL."),
    ),
    (
        "massive-json-no-calendar",
        "massive-json",
        "bad-calendar",
        "offline",
        "ROLLBACK",
        None,
        ("Schema mất nhóm lịch", "Calendar intents dropped from the schema"),
        (
            "Chỉ schema khác: thiếu ba ý định calendar_*.",
            "Only the schema differs: the three calendar_* intents are missing.",
        ),
    ),
    (
        "massive-json-wrong-template",
        "massive-json",
        "bad-wrong-template",
        "offline",
        "HOLD",
        (
            "massive-json-wrong-template-100",
            "bad-wrong-template",
            "smoke",
            ("Sai chat template, mới có 100 câu", "Wrong chat template, only 100 rows"),
            (
                "Template kiểu Llama-2 ([INST]) trên model Qwen. Chỉ 100 câu trong khi contract cần 300, nên chưa đủ "
                "bằng chứng. Cùng bản này trên 600 câu cho ROLLBACK.",
                "A Llama-2 style template ([INST]) on a Qwen model. Only 100 rows where the contract needs 300, so "
                "there is not enough evidence. The same release on 600 rows gives ROLLBACK.",
            ),
        ),
        ("Sai chat template", "Wrong chat template"),
        ("Template kiểu Llama-2 ([INST]) trên model Qwen.", "A Llama-2 style template ([INST]) on a Qwen model."),
    ),
]


def judge(contract, pairs, stable_id, candidate_id):
    """(verdict, failures, number of all failures) as they go into a record."""
    verdict = asdict(decide(contract, pairs, stable_id=stable_id, candidate_id=candidate_id))
    failures = find_failures(contract, pairs, len(pairs))
    shown = [] if contract.name in NO_TEXT else failures[:MAX_FAILURES]
    texts = [{"input": f.input, "expected": f.expected, "stable": f.stable, "candidate": f.candidate} for f in shown]
    return verdict, texts, len(failures)


def _side(path):
    """(rows, release id) of a result file of the run."""
    text = path.read_text(encoding="utf-8")
    return read_rows(text), json.loads(text.split("\n", 1)[0])["release_id"]


def _record(files, contract_name, release, split, case_id, title, change, recorded_at, hardware):
    contract = load_contract(ROOT / "contracts" / f"{contract_name}.toml")
    paths = [f"releases/{contract_name}/{name}.toml" for name in ("stable", release)]
    (stable, stable_id), (candidate, candidate_id) = (_side(files[path, split]) for path in paths)
    verdict, failures, total = judge(contract, pair(stable, candidate), stable_id, candidate_id)
    return {
        "schema": 1,
        "id": case_id,
        "title": dict(zip(("vi", "en"), title, strict=True)),
        "contract": contract_name,
        "change": dict(zip(("vi", "en"), change, strict=True)),
        "recorded_at": recorded_at,
        "hardware": hardware,
        "model": dict(zip(("stable", "candidate"), (load_release(ROOT / p).model["file"] for p in paths), strict=True)),
        "verdict": verdict,
        "failures": failures,
        "failures_total": total,
    }


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False) + "\n", "utf-8", newline="\n")


def _write_sample(source, path):
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").split("\n") if line]
    lines = (json.dumps({k: row[k] for k in SAMPLE_KEYS}, ensure_ascii=False) + "\n" for row in rows)
    path.write_text("".join(lines), "utf-8", newline="\n")


def hardware(env):
    cards = sorted({line.split(", ")[1] for line in env["gpus"]})
    return f"Kaggle, {len(env['gpus'])}x {', '.join(cards)}, llama.cpp {env['llama_cpp']}"


def main(archive=None, out=OUT, samples=SAMPLES):
    archive = archive or check_run.RUNS / "run" / "v0.1" / "results.zip"
    jobs = run.plan(run.load_jobs(ROOT), ROOT)
    files = check_run.extract(archive, jobs, check_run.RUNS / "run" / "files")
    with zipfile.ZipFile(archive) as z:
        env = json.loads(z.read("env.json"))
        recorded_at = date(*z.getinfo("env.json").date_time[:3]).isoformat()
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for case_id, contract, release, split, want, reserve, title, change in CASES:
        record = _record(files, contract, release, split, case_id, title, change, recorded_at, hardware(env))
        decision = record["verdict"]["decision"]
        if decision != want and reserve:
            print(f"{case_id}: ra {decision}, không phải {want}; dùng ca dự phòng đã đăng ký")
            case_id, release, split, title, change = reserve
            record = _record(files, contract, release, split, case_id, title, change, recorded_at, hardware(env))
        _write(out / f"{case_id}.json", record)
        verdict = record["verdict"]
        index.append({"id": case_id, "title": record["title"], "contract": contract, "decision": verdict["decision"]})
        print(f"{case_id}: {verdict['decision']} ({', '.join(verdict['reasons'])}), n={verdict['n']}")
    _write(out / "index.json", {"schema": 1, "records": index})
    samples.mkdir(parents=True, exist_ok=True)
    for name, (release, split) in SAMPLE_FILES.items():
        _write_sample(files[f"releases/massive-json/{release}.toml", split], samples / f"{name}.jsonl")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    main(*(Path(a) for a in sys.argv[1:2]))
