"""Tasks 0.3-0.5: call path, model and prompt, good and bad variants (stdlib only).

experiment(run) holds every decision and gets its rows from run(jobs). The notebook passes a run that calls the models;
scripts/analyze_phase0.py passes one that reads the downloaded files. Both take the same path through the same code.
"""

import heapq
import json
import math
import re
import threading
from collections import Counter, defaultdict
from functools import cache
from statistics import median

import score as sc
from phase0 import MODELS, Rejected, ServerDied, chat, complete, config, gpu_memory, job_id, load, on_both_gpus, run_model
from phase0 import get_model as fetch_model

# candidate -> (bytes, its Q2, its better quant). Sizes from the Hugging Face tree API, 2026-12-25. Better quant: the
# largest file under 2 GB and under 1.5x the candidate, so the 1.5x latency limit does not decide by file size alone.
CANDIDATES = {
    "Qwen3.5-0.8B-Q8_0.gguf": (811843840, "Qwen3.5-0.8B-UD-Q2_K_XL.gguf", "Qwen3.5-0.8B-UD-Q8_K_XL.gguf"),
    "Qwen3-1.7B-Q4_K_M.gguf": (1107409472, "Qwen3-1.7B-UD-Q2_K_XL.gguf", "Qwen3-1.7B-UD-Q6_K_XL.gguf"),
    "Qwen3.5-2B-Q4_K_M.gguf": (1280835840, "Qwen3.5-2B-UD-Q2_K_XL.gguf", "Qwen3.5-2B-UD-Q6_K_XL.gguf"),
}
# Model cards, section on non-thinking text tasks, read 2026-12-25. The Qwen3 card gives no presence_penalty there.
QWEN35_CARD = {"temperature": 1.0, "top_p": 1.0, "top_k": 20, "min_p": 0.0, "presence_penalty": 2.0, "repeat_penalty": 1.0}
QWEN3_CARD = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0}
PATHS = ("chat-schema", "completion-schema", "chat-free")  # order of preference
PROMPTS = ("P1", "P2", "P3")  # no examples, 8 fixed, 8 nearest
GOOD = ("rerun", "reworded", "better-quant")
BAD = ("half-labels", "wrong-template", "q2", "max-16-tokens", "card-params", "broken-calendar")

SYSTEM = """You label Vietnamese voice-assistant requests.
Reply with one JSON object and nothing else, in this form: {{"intent": "<intent>", "slots": {{"<slot name>": ["<value>"]}}}}
"intent" is exactly one of: {intents}.
"slots" holds only the slots that appear in the request; use {{}} when there are none. Slot names: {slots}.
Copy every value word for word from the request."""
REWORDED = """Your task is to understand what people say in Vietnamese to a voice assistant.
Answer only with a single JSON object shaped like {{"intent": "<intent>", "slots": {{"<slot name>": ["<value>"]}}}}, with no other text.
Choose the "intent" from this list and nowhere else: {intents}.
In "slots", include just the slots found in the sentence, or {{}} if it has none. The possible slot names are: {slots}.
Each value must be copied from the sentence without changing any word."""
WRONG_JINJA = "{% for m in messages %}[INST] {{ m['content'] }} [/INST]\n{% endfor %}"


# --- prompts
@cache
def examples():
    return load("examples")


@cache
def intents():
    """All 60 intents, the most frequent in the examples first."""
    count = Counter(r["expected"]["intent"] for r in examples())
    return sorted(count, key=lambda k: (-count[k], k))


@cache
def slot_names():
    return sorted({k for r in examples() for k in r["expected"]["slots"]})


def half_labels():
    """Every second intent by frequency: 30 stay, 30 are dropped (the most frequent one included)."""
    return intents()[1::2]


def grams(text):
    text = f" {sc.norm(text)} "
    return Counter(text[i : i + n] for n in (2, 3, 4) for i in range(len(text) - n + 1))


@cache
def index():
    docs = [grams(r["input"]) for r in examples()]
    df = Counter(g for d in docs for g in d)
    idf = {g: math.log((1 + len(docs)) / (1 + c)) + 1 for g, c in df.items()}
    postings = defaultdict(list)
    for i, d in enumerate(docs):
        length = math.sqrt(sum((c * idf[g]) ** 2 for g, c in d.items()))
        for g, c in d.items():
            postings[g].append((i, c * idf[g] / length))
    return idf, postings


@cache  # 60 ms each, and most variants ask for the same rows
def nearest(text, without=()):
    """The 8 closest examples by TF-IDF over character 2-4-grams, the closest last. without: intents to leave out."""
    idf, postings = index()
    total = Counter()
    for g, c in grams(text).items():
        for i, weight in postings.get(g, ()):
            total[i] += c * idf[g] * weight
    # rounded, so that the last bit of a float cannot change the prompts (and job ids) between Linux and Windows
    allowed = ((i, round(s, 9)) for i, s in total.items() if examples()[i]["expected"]["intent"] not in without)
    best = heapq.nsmallest(8, allowed, key=lambda x: (-x[1], x[0]))
    return [examples()[i] for i, _ in reversed(best)]


@cache
def fixed():
    """The first example of each of the 8 most frequent intents."""
    return [next(r for r in examples() if r["expected"]["intent"] == name) for name in intents()[:8]]


def messages(row, style, system=SYSTEM, labels=None, without=()):
    shots = {"P1": lambda: [], "P2": fixed, "P3": lambda: nearest(row["input"], without)}[style]()
    shots = [r for r in shots if r["expected"]["intent"] not in without]
    names = [i for i in sorted(labels or intents()) if i not in without]
    lines = [f"Request: {r['input']}\nJSON: {json.dumps(r['expected'], ensure_ascii=False)}\n\n" for r in shots]
    return [
        {"role": "system", "content": system.format(intents=", ".join(names), slots=", ".join(slot_names()))},
        {"role": "user", "content": "".join(lines) + f"Request: {row['input']}\nJSON:"},
    ]


def schema(labels):
    # shortcut: slot names are not in the grammar, 55 optional keys in a fixed order; add them if names are often wrong
    slots = {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"}}}
    return {"type": "object", "properties": {"intent": {"enum": sorted(labels)}, "slots": slots},
            "required": ["intent", "slots"], "additionalProperties": False}


def chatml(msgs):
    """What the Qwen3 and Qwen3.5 templates render for these messages with thinking off."""
    turns = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in msgs)
    return turns + "<|im_start|>assistant\n<think>\n\n</think>\n\n"


def make_job(model, path, style, rows, part, *, system=SYSTEM, labels=None, wrong_template=False, no_calendar=False, **options):
    """One job = one model + one configuration + the prompt of every row."""
    # damaged rows last: alternating system prompts would miss the prompt cache and look like a slower variant
    rows = sorted(rows, key=lambda r: no_calendar and "calendar" in r["slices"])
    labels = labels or intents()
    if path == "chat-schema":
        wrapper = {"name": "massive", "strict": True, "schema": schema(labels)}
        options["response_format"] = {"type": "json_schema", "json_schema": wrapper}
    elif path == "completion-schema":
        options["json_schema"] = schema(labels)
    prompts = {}
    for row in rows:
        broken = no_calendar and "calendar" in row["slices"]
        without = tuple(i for i in intents() if i.startswith("calendar_")) if broken else ()
        msgs = messages(row, style, system, labels, without)
        if path == "completion-schema":
            wrong = "".join(f"[INST] {m['content']} [/INST]\n" for m in msgs)
            prompts[row["id"]] = wrong if wrong_template else chatml(msgs)
        else:
            prompts[row["id"]] = msgs
    if wrong_template and path != "completion-schema":
        options["server"] = ["--jinja", "--chat-template", WRONG_JINJA]
    conf = config(model, **options)
    return {"id": job_id(conf, part, prompts), "model": model, "config": conf, "prompts": prompts, "rows": rows}


def variant_jobs(cell, rows, part):
    """The chosen cell ("stable") and its 3 good and 6 bad variants."""
    model, path, style = cell["model"], cell["path"], cell["prompt"]
    _, q2, better = CANDIDATES[model]
    card = QWEN35_CARD if model.startswith("Qwen3.5") else QWEN3_CARD

    def job(m=model, s=style, p=part, **kw):
        return make_job(m, path, s, rows, p, **kw)

    return {
        "stable": job(),
        "rerun": job(p=f"{part}-rerun"),
        "reworded": job(system=REWORDED),
        "better-quant": job(better),
        "half-labels": job(s="P1", labels=half_labels()),
        "wrong-template": job(wrong_template=True),
        "q2": job(q2),
        "max-16-tokens": job(max_tokens=16),
        "card-params": job(**card),
        "broken-calendar": job(no_calendar=True),
    }


# --- the experiment
def experiment(run):
    """run(jobs, together=False) -> for each job, {row id: result row}. Returns everything the table needs."""
    smoke, labels = load("smoke"), set(intents())
    dropped = labels - set(half_labels())
    assert len(dropped) == 30 and sum(r["expected"]["intent"] in dropped for r in smoke) >= 0.4 * len(smoke)

    def scores(rows, results):
        return [sc.score(results.get(r["id"]), r["expected"], labels) for r in rows]

    # 0.3: 5 sentences on every path; the last one is sent twice in a row to see the prompt cache
    probe = [*smoke[:5], {**smoke[4], "id": smoke[4]["id"] + "-again"}]
    tries = [(m, p) for m in CANDIDATES for p in PATHS]
    probes = []
    for (m, p), got in zip(tries, run([make_job(m, p, "P1", probe, "probe") for m, p in tries]), strict=True):
        again = got.get(probe[-1]["id"], {})
        reason = next((r.get("failed") or r.get("error") for r in got.values() if r.get("failed") or r.get("error")), "")
        valid = sum(sc.parse_output(got.get(r["id"], {}).get("output"), labels) is not None for r in smoke[:5])
        probes.append({"model": m, "path": p, "valid": valid, "cached": again.get("cached_tokens"), "reason": reason})
    # most valid answers, ties go to the first path; a model with no valid answer is dropped
    paths = {}
    for m in CANDIDATES:
        best = max((x for x in probes if x["model"] == m), key=lambda x: x["valid"])
        if best["valid"]:
            paths[m] = best["path"]
    report = {"probes": probes, "cells": [], "choice": None, "overall": "NO-GO"}
    if not paths:
        return report

    # 0.4: every model that has a path x 3 prompts x 100 sentences
    grid = [(m, s) for m in paths for s in PROMPTS]
    for (m, s), got in zip(grid, run([make_job(m, paths[m], s, smoke, "smoke") for m, s in grid]), strict=True):
        vram = max((r["vram_mb"] for r in got.values() if r.get("vram_mb")), default=None)
        report["cells"].append({"model": m, "path": paths[m], "prompt": s, "size": CANDIDATES[m][0], "vram": vram,
                                **sc.summary(scores(smoke, got))})
    cell, _ = sc.select(report["cells"])
    if cell is None:
        return report
    report["choice"] = cell

    # Do two servers slow each other down? 20 sentences alone, then both at once
    q2 = CANDIDATES[cell["model"]][1]
    alone, both = ([make_job(m, cell["path"], cell["prompt"], smoke[:20], part) for m in (cell["model"], q2)]
                   for part in ("alone20", "both20"))
    apart = [run([job])[0] for job in alone]
    report["interference"] = []
    for m, a, b in zip((cell["model"], q2), apart, run(both, together=True), strict=True):
        a, b = (sc.numbers(scores(smoke[:20], x), "latency_ms") for x in (a, b))
        report["interference"].append({"model": m, "alone": median(a) if a else None, "both": median(b) if b else None})

    # 0.5: good and bad variants against the chosen cell
    primary = ["intent", "slots_f1"] if cell["slots_f1"] >= 0.4 else ["intent"]
    report["primary"] = primary

    def compare(rows, part, names):
        jobs = variant_jobs(cell, rows, part)
        got = dict(zip(names, run([jobs[n] for n in names]), strict=True))
        base = scores(rows, got["stable"])
        out = {}
        for n in names[1:]:
            mine = scores(rows, got[n])
            out[n] = {**sc.summary(mine), "changed": sc.changed(got["stable"], got[n], labels),
                      "verdict": sc.verdict(base, mine, primary), "plain": sc.verdict(base, mine, primary, divide=False)}
        return out

    variants = report["variants"] = compare(smoke, "smoke", ["stable", *GOOD, *BAD])

    def removed(result):
        return result["verdict"]["decision"] == "ROLLBACK"

    again = report["changed"] = variants["rerun"]["changed"]
    stability = sc.grade(again, 0.02, 0.02, low=True)
    if stability != "GO":  # turn the prompt cache off and measure again
        first, second = run([make_job(cell["model"], cell["path"], cell["prompt"], smoke, part, cache_prompt=False)
                             for part in ("smoke", "smoke-rerun")])
        report["changed_no_cache"] = sc.changed(first, second, labels)
        stability = sc.worst(["ADJUST", sc.grade(report["changed_no_cache"], 0.05, 0.05, low=True)])

    caught = sum(removed(variants[n]) for n in BAD)
    lost = [n for n in GOOD if removed(variants[n])]
    report["lost_first"] = len(lost)
    if len(lost) == 1:  # the second result decides
        report["second"] = compare(load("offline100"), "offline100", ["stable", *lost])
        lost = [n for n in lost if removed(report["second"][n])]
    grades = sc.grade_cell(cell)
    report["criteria"] = [
        ("Intent accuracy", percent(cell["intent"]), grades["intent"]),
        ("JSON hợp lệ", percent(cell["json"]), grades["json"]),
        ("Câu đổi kết quả khi chạy lại", percent(again)
         + (f"; tắt cache: {percent(report['changed_no_cache'])}" if "changed_no_cache" in report else ""), stability),
        ("Độ trễ p50", number(cell["p50"], " ms"), grades["p50"]),
        ("Bắt lỗi", f"{caught}/6", sc.grade(caught, 4, 3)),
        ("Gỡ nhầm bản tốt", f"{report['lost_first']}/3"
         + (f"; chạy lại trên offline100: {len(lost)}/3" if "second" in report else ""), sc.grade(len(lost), 0, 1, low=True)),
    ]
    report["overall"] = sc.worst(g for _, _, g in report["criteria"])
    return report


# --- the table
def percent(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def number(x, unit=""):
    return "-" if x is None else f"{x:.0f}{unit}"


def table(head, rows):
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def stats(r):
    return [r["n"], r["errors"], percent(r["intent"]), percent(r["slots_f1"]), percent(r["slots_row"]), percent(r["exact"]),
            percent(r["json"]), number(r["p50"]), number(r["p95"]), number(r["tokens"])]


STATS = ["Số câu", "Lỗi", "Intent", "Slot F1 (micro)", "Slot F1 (TB câu)", "Khớp hoàn toàn", "JSON hợp lệ", "p50 ms", "p95 ms",
         "Token TB"]


def markdown(report):
    def variant_rows(results):
        for name, r in results.items():
            v, low_high = r["verdict"], []
            for metric, (mean, low, high) in v["intervals"].items():
                low_high.append(f"{metric} {100 * mean:+.1f} [{100 * low:+.1f}, {100 * high:+.1f}]")
            yield [name, "tốt" if name in GOOD else "lỗi", *stats(r), percent(r["changed"]), "<br>".join(low_high),
                   f"{v['decision']} ({', '.join(v['reasons'])})", r["plain"]["decision"]]

    head = ["Bản", "Loại", *STATS, "Đổi so với stable", "Hiệu số (điểm %)", "Kết luận", "Alpha 0,05 không chia"]
    parts = [f"## Kết luận: {report['overall']}\n"]
    if "criteria" in report:
        parts.append(table(["Tiêu chí", "Đo được", "Mức"], report["criteria"]))
    parts += ["## 0.3 Đường ra JSON\n", table(["Model", "Đường gọi", "Hợp lệ", "Token từ cache khi gửi lại", "Lỗi đầu tiên"], (
        [p["model"], p["path"], f"{p['valid']}/5", number(p["cached"]), re.sub(r"[^\w .,:/()-]", " ", p["reason"])[:120]]
        for p in report["probes"]))]
    parts += ["## 0.4 Model và prompt\n", table(["Model", "Prompt", "Đường gọi", *STATS, "VRAM MiB"], (
        [c["model"], c["prompt"], c["path"], *stats(c), number(c["vram"])] for c in report["cells"]))]
    if cell := report["choice"]:
        parts.append(f"Chọn: {cell['model']}, {cell['prompt']}, {cell['path']}. Chỉ số chính: {', '.join(report['primary'])}.\n")
        parts.append(table(["Model", "p50 một mình (ms)", "p50 hai GPU (ms)", "Chênh", "Ảnh hưởng nhau (> 20%)"], (
            [i["model"], number(i["alone"]), number(i["both"]), *(
                [percent(d := i["both"] / i["alone"] - 1), "có" if abs(d) > 0.2 else "không"]
                if i["alone"] and i["both"] else ["-", "-"])]
            for i in report["interference"])))
        parts += ["## 0.5 Bản tốt và bản lỗi\n", table(head, variant_rows(report["variants"]))]
        if "second" in report:
            parts += ["Chạy lại trên offline100:\n", table(head, variant_rows(report["second"]))]
    return "\n".join(parts)


# --- on Kaggle
def pipeline(session, command, temp, get_model=fetch_model):
    def run(jobs, together=False):
        for job in jobs:
            session.plan(job["id"], job["rows"])
        todo = [job for job in jobs if not session.is_done(job["id"])]
        # shortcut: a "together" pair cut by the end of a session finishes without overlap, run both again if that happens
        barrier = threading.Barrier(len(todo)) if together and todo else None
        on_both_gpus([lambda gpu, job=job: one(job, gpu, barrier) for job in todo])
        return [{r["id"]: r for r in session.rows(job["id"])} for job in jobs]

    def one(job, gpu, barrier):
        request, prompts = job["config"]["request"], job["prompts"]

        def work(server):
            if barrier:
                try:
                    barrier.wait(900)
                except threading.BrokenBarrierError:
                    print(f"{job['id']}: the other server is not up, running alone", flush=True)
            memory = gpu_memory(gpu)

            def call(row):
                prompt = prompts[row["id"]]
                reply = (complete if isinstance(prompt, str) else chat)(server, prompt, request)
                return {**reply, "gpu": gpu, "vram_mb": memory}

            session.run_job(job["id"], job["rows"], call, expected=(Rejected,))

        path = get_model(job["model"], temp)
        print(f"{job['id']}: {job['model']} on GPU {gpu}", flush=True)
        try:
            run_model(session, command, path, gpu, job["id"], job["config"], work)
        except ServerDied as e:
            print(f"{job['id']}: skipped, {e}", flush=True)
            if e.mid_run:
                return  # not a result: the job stays open and the next session tries again
            died = e

            def fail(row):
                raise died

            session.run_job(job["id"], job["rows"], fail, expected=(ServerDied,))
        finally:
            if barrier:
                barrier.abort()  # the other server must not wait for one that is gone

    text = markdown(experiment(run))
    print(text, flush=True)
    (session.logs / "report.md").write_text(text, encoding="utf-8")


assert all(name in MODELS for model, (_, *others) in CANDIDATES.items() for name in (model, *others))
