"""Read the results.zip of the experiment: uv run python experiments/gate/analyze.py <results.zip> [page.md]

Writes docs/results.md and, next to it, results.json. Every rule is in protocol.md. The page is rendered from the JSON
alone, and the same archive always gives the same bytes.
"""

import hashlib
import json
import random
import re
import sys
import tomllib
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import cache
from math import sqrt
from pathlib import Path
from statistics import NormalDist, fmean, median

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "kaggle/src"), str(ROOT / "scripts"), str(ROOT)]

import check_run  # noqa: E402

from lrg.core.config import load_contract, load_release  # noqa: E402
from lrg.core.gate import _slow_or_long, decide_scores, score_pairs  # noqa: E402
from lrg.core.io import pair, read_rows  # noqa: E402
from lrg.core.stats import paired_interval  # noqa: E402

PAGE = ROOT / "docs/results.md"
SIZES, REPS = (100, 200, 300, 400, 600), 1000
# rows registered in protocol.md
ROWS = {
    "offline": 600,
    "truth": 1000,
    "xquad600": 600,
    "xquad_truth": 481,
    "wikilingua300": 300,
    "wikilingua_truth": 1000,
    "bfcl300": 300,
    "bfcl_truth": 284,
}
JOB = re.compile(r"(?P<rid>[0-9a-f]{12})-(?P<part>\w+(?:-rerun)?)-[0-9a-f]{12}-.+-[0-9a-f]{8}")
CANARY = re.compile(r"canary-.+-[0-9a-f]{12}-(?P<rid>[0-9a-f]{12})-.+-[0-9a-f]{8}")
OPERATIONAL = {"latency_up", "tokens_up", "no_latency_data", "no_tokens_data"}

GATES = {
    "alive": "Cổng 1 (chỉ sống/chết)",
    "ops": "Cổng 2 (vận hành)",
    "mean": "Cổng 3 (điểm trung bình)",
    "repo": "Cổng 4 (cổng của repo)",
}
DECIDING = ("ops", "mean", "repo")  # gate 1 has no prediction and no curve
LAYERS = {"repo": "Lớp offline", "canary": "Lớp canary", "both": "Cả hai lớp"}
SIDES = {"held-out": "giữ kín", "tune": "chỉnh", "all": "cả hai phần"}
LABELS = {"bad": "xấu", "grey": "xám", "good": "tốt", None: "-"}


# --- reading


def read(archive):
    """({(release_id, part): rows}, {the same: rows so far of unfinished files}, info). Part "canary" is a canary."""
    done, unfinished = {}, {}
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        for name in sorted(names):
            if not (name.startswith("out/") and name.endswith(".jsonl")):
                continue
            stem = name.removeprefix("out/").removesuffix(".jsonl")
            found = CANARY.fullmatch(stem) or JOB.fullmatch(stem)
            if not found:
                raise ValueError(f"{name}: tên file lạ")
            key = found["rid"], found.groupdict().get("part", "canary")
            raw = z.read(name)
            mark = json.loads(z.read(f"out/{stem}.done")) if f"out/{stem}.done" in names else None
            if mark != {"rows": raw.count(b"\n"), "sha256": hashlib.sha256(raw).hexdigest()}:
                unfinished[key] = raw.count(b"\n")
                continue
            if key in done:
                raise ValueError(f"{name}: hai kết quả cho cùng một việc")
            done[key] = [json.loads(line) for line in raw.decode().split("\n") if line]
        env = json.loads(z.read("env.json"))
        sessions = []
        for name in sorted((n for n in names if re.fullmatch(r"logs/env-\d+\.json", n)), key=lambda n: (len(n), n)):
            y, m, d = z.getinfo(name).date_time[:3]
            info = json.loads(z.read(name))
            sessions.append(
                {"date": f"{y}-{m:02}-{d:02}", **{k: info.get(k) for k in ("gpus", "build", "protocol_v1")}}
            )
        progress = json.loads(z.read("progress.json"))
    info = {
        "sha256": hashlib.sha256(Path(archive).read_bytes()).hexdigest(),
        **{k: env.get(k) for k in ("protocol_v1", "pilot", "llama_cpp", "build")},
        "sessions": sessions,
        **{k: progress.get(k) for k in ("finished", "left", "warnings", "error")},
    }
    return done, unfinished, info


@cache
def contract_of(name):
    return load_contract(ROOT / f"contracts/{name}.toml")


def pairs_of(stable, candidate):
    return pair(
        *(read_rows("\n".join(json.dumps(r, ensure_ascii=False) for r in rows)) for rows in (stable, candidate))
    )


def score(contract, stable, candidate):
    return score_pairs(contract, pairs_of(stable, candidate))


# --- one release


def wilson(k, n):
    """95% interval of k/n; None without any case."""
    if not n:
        return None
    z = NormalDist().inv_cdf(0.975)
    middle, half = k + z * z / 2, z * sqrt(k * (n - k) / n + z * z / 4)
    return max(0.0, (middle - half) / (n + z * z)), min(1.0, (middle + half) / (n + z * z))


def gates(contract, scored):
    """The four gates of the protocol on the same pairs: {gate: (decision, reasons)}."""
    n = len(scored)
    dead = all(p.candidate_error for p in scored)
    ops = ["all_errors"] if dead else []
    if (sum(p.candidate_error for p in scored) - sum(p.stable_error for p in scored)) / n > 0.01:
        ops.append("errors_up")
    ops += _slow_or_long(contract, scored)[0]
    worse = [
        f"worse:{m}"
        for m in contract.primary
        if round(fmean(p.candidate.values[m] for p in scored) - fmean(p.stable.values[m] for p in scored), 8) < -0.05
    ]
    verdict = decide_scores(contract, scored, stable_id="", candidate_id="")
    simple = {"alive": ["all_errors"] if dead else [], "ops": ops, "mean": worse}
    return {
        **{g: {"decision": "ROLLBACK" if why else "PROMOTE", "reasons": why} for g, why in simple.items()},
        "repo": {"decision": verdict.decision, "reasons": list(verdict.reasons)},
    }


def drops(contract, scored):
    """{metric: (points lost, low, high)}, the 95% interval in points."""
    result = {}
    for m in contract.primary:
        delta, low, high = paired_interval([p.candidate.values[m] - p.stable.values[m] for p in scored], 0.025)
        result[m] = round(-100 * delta, 6) + 0.0, -100 * high, -100 * low  # + 0.0: no "-0"
    return result


def label(lost):
    """(label, is it sure) from the drops on the truth rows."""
    lost = lost.values()
    if any(drop > 5 for drop, _, _ in lost):
        return "bad", any(low > 5 for _, low, _ in lost)
    if all(drop < 2 for drop, _, _ in lost):
        return "good", all(high < 2 for _, _, high in lost)
    return "grey", all(high <= 5 for _, _, high in lost) and any(low >= 2 for _, low, _ in lost)


def shown(lost):
    return {m: {k: round(v, 6) for k, v in zip(("drop", "low", "high"), x, strict=True)} for m, x in lost.items()}


def layers(rows, offline):
    """The canary (its repeat, if it had to be repeated) and both layers together."""
    tries = [r for r in rows if "decision" in r]
    last = tries[-1]
    finish = [e["data"] for e in last["events"] if e["kind"] == "finish"]
    canary = {"decision": last["decision"], "reasons": finish[-1]["reasons"] if finish else ["infra_unhealthy"]}
    two = [offline, canary]
    if stop := [x for x in two if x["decision"] == "ROLLBACK"]:
        both = "ROLLBACK", stop
    else:
        both = ("PROMOTE" if all(x["decision"] == "PROMOTE" for x in two) else "HOLD"), two
    reasons = [
        f"{name}: {r}" for name, x in zip(("offline", "canary"), two, strict=True) if x in both[1] for r in x["reasons"]
    ]
    checks = [e["data"] for e in last["events"] if e["kind"] == "rollback_check"]
    details = {
        "tries": [r["decision"] for r in tries],
        "pauses": sum(e["kind"] == "pause" for r in tries for e in r["events"]),
        "seconds": last["seconds"],
        "check": {k: checks[-1].get(k) for k in ("verified", "seconds")} if checks else None,
    }
    return {"canary": canary, "both": {"decision": both[0], "reasons": reasons}}, details


def curve(args):
    """Resampled rows of the gate split: {n: {gate: share of ROLLBACK}}."""
    name, contract_name, scored, reps = args
    contract, result = contract_of(contract_name), {}
    for n in SIZES:
        if n > len(scored):
            break
        rng = random.Random(f"20261225:{name}:{n}")
        sized = replace(contract, min_samples=n)
        seen = dict.fromkeys(DECIDING, 0)
        for _ in range(reps):
            verdicts = gates(sized, rng.choices(scored, k=n))
            for g in seen:
                seen[g] += verdicts[g]["decision"] == "ROLLBACK"
        result[str(n)] = {g: k / reps for g, k in seen.items()}
    return result


def examine(entry, stable_entry, side, family, done, unfinished):
    """Everything about one release except the curve; and its scored gate rows."""
    release = load_release(ROOT / entry["release"])
    contract, rid, stable = contract_of(release.contract), entry["release_id"], stable_entry["release_id"]
    gate_part, truth_part = entry["splits"]
    result = {
        "name": release.name,
        "side": side,
        "family": family,
        "contract": contract.name,
        "output": contract.family + (" tool call" if contract.options.get("mode") == "tool_call" else ""),
        "release_id": rid,
        "massive": entry["canary"],
        "missing": [],
        "not_runnable": False,
        "n": {},
        "errors": {},
        "other_session": [],
        "identical": False,
        "label": None,
        "sure": None,
        "drops": {},
        "gate_drops": {},
        "limits": None,
        "gates": {},
        "gates_before": None,
        "canary": None,
        "curve": None,
    }

    def get(who, part, name):
        if (who, part) not in done:
            result["missing"].append(name + (" (dở dang)" if (who, part) in unfinished else ""))
        return done.get((who, part))

    old = get(stable, gate_part, f"stable {gate_part}")
    rows, truth = get(rid, gate_part, gate_part), get(rid, truth_part, truth_part)
    stable_truth = get(stable, truth_part, f"stable {truth_part}")
    canary = get(rid, "canary", "canary") if entry["canary"] else None
    result["not_runnable"] = any(r.get("not_runnable") for part in (rows, truth) for r in part or ())
    if result["not_runnable"]:
        result["gates"] = {g: {"decision": "ROLLBACK", "reasons": ["not_runnable"]} for g in GATES}
        return result, None

    def compare(key, part, cached, new):
        """Scored pairs; None when a side is missing or was asked other questions."""
        if cached is None or new is None:
            return None
        if {r["id"] for r in cached} != {r["id"] for r in new}:
            result["missing"].append(f"{part} (khác bộ câu của stable)")
            return None
        scored = score(contract, cached, new)
        result["n"][key] = len(scored)
        result["errors"][key] = [sum(p.stable_error for p in scored), sum(p.candidate_error for p in scored)]
        if {r.get("session") for r in cached} != {r.get("session") for r in new}:
            result["other_session"].append(key)
        return scored

    scored = compare("gate", gate_part, old, rows)
    if scored:
        result["gates"] = gates(contract, scored)
        if result["gates"]["repo"]["decision"] == "PAUSE":
            again = get(stable, f"{gate_part}-rerun", f"stable {gate_part}-rerun")
            if again:  # stable failed: its second run replaces the first for all gates
                result["gates_before"], result["other_session"] = result["gates"], []
                scored = compare("gate", gate_part, again, rows)
                result["gates"], old = gates(contract, scored) if scored else {}, again
    if scored:
        result["gate_drops"] = {m: x["drop"] for m, x in shown(drops(contract, scored)).items()}
        said = check_run._said
        result["identical"] = all(said(s) == said(c) for s, c in pairs_of(old, rows))
        if canary:
            more, result["canary"] = layers(canary, result["gates"]["repo"])
            result["gates"].update(more)
    on_truth = compare("truth", truth_part, stable_truth, truth)
    if on_truth:
        lost = drops(contract, on_truth)
        result["label"], result["sure"] = label(lost)
        result["drops"] = shown(lost)
        up, notes = _slow_or_long(contract, on_truth)
        result["limits"] = "unknown" if notes else "over" if up else "ok"
    return result, scored


# --- all releases


def usable(r):
    return not r["not_runnable"] and not [m for m in r["missing"] if not m.startswith("canary")]


def outcome(r, gate, key="gates"):
    """What the decision of one gate means for one release (protocol.md, "Cách đếm")."""
    verdict = (r[key] or r["gates"])[gate]
    decision = verdict["decision"].replace("PAUSE", "HOLD")
    if r["label"] == "grey":
        return "grey"
    if r["label"] == "bad":
        return {"ROLLBACK": "caught", "PROMOTE": "missed", "HOLD": "held_bad"}[decision]
    reasons = {x.split(": ")[-1] for x in verdict["reasons"]}
    if decision == "ROLLBACK" and r["limits"] == "over" and reasons <= OPERATIONAL:
        return "ops_right"
    return {"ROLLBACK": "false_block", "PROMOTE": "passed", "HOLD": "held_good"}[decision]


def tally(releases, gate, key="gates"):
    results = [(r, outcome(r, gate, key)) for r in releases]
    seen = [o for _, o in results]
    count = {o: seen.count(o) for o in
             ("caught", "missed", "held_bad", "false_block", "passed", "held_good", "ops_right")}  # fmt: skip
    decisions = [(r["label"], (r[key] or r["gates"])[gate]["decision"]) for r in releases]
    bad, good = (sum(r["label"] == x for r in releases) for x in ("bad", "good"))
    n = good - count["ops_right"]
    groups = {"none": [0, 0], "under2": [0, 0]}  # false blocks, releases
    for r, o in results:
        if r["label"] == "good" and o != "ops_right":
            group = groups["none" if max(d["drop"] for d in r["drops"].values()) <= 0 else "under2"]
            group[0] += o == "false_block"
            group[1] += 1
    return {
        "releases": len(releases),
        "bad": bad,
        "good": good,
        **count,
        "false_block_n": n,
        "caught_95": wilson(count["caught"], bad),
        "false_block_95": wilson(count["false_block"], n),
        "false_block_by_drop": groups,
        "grey": {d: decisions.count(("grey", d)) + (d == "HOLD") * decisions.count(("grey", "PAUSE"))
                 for d in ("ROLLBACK", "PROMOTE", "HOLD")},
        "paused": sum(d == "PAUSE" for _, d in decisions),
    }  # fmt: skip


def table(releases, names, key="gates"):
    """{side: {gate: tally}}"""
    return {
        side: {g: tally([r for r in releases if side in (r["side"], "all")], g, key) for g in names} for side in SIDES
    }


def versus(repo, other):
    """Fixed before the run: at least as good on both counts and better on one."""
    more, fewer = repo["caught"] - other["caught"], other["false_block"] - repo["false_block"]
    if more == fewer == 0:
        return "tie"
    if more >= 0 and fewer >= 0:
        return "repo"
    return "other" if more <= 0 and fewer <= 0 else "trade"


def predictions(releases):
    """Label and gates 2-4 against the table written before the run."""
    text = (ROOT / "experiments/gate/protocol.md").read_text(encoding="utf-8")
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| ")]
    planned = {r[0]: r[2:] for r in rows if len(r) == 7 and r[1] in ("chỉnh", "giữ kín")}
    result = []
    for r in filter(usable, releases):
        drop, kind, *decisions = planned[r["name"]]
        got = [r["gates"][g]["decision"] for g in DECIDING]
        worst = max(d["drop"] for d in r["drops"].values())
        result.append({"name": r["name"], "drop": [float(drop), worst], "label": [kind, LABELS[r["label"]]],
                       **{g: [a, b] for g, a, b in zip(DECIDING, decisions, got, strict=True)}})  # fmt: skip
    return result


def analyze(archive, reps=None):
    done, unfinished, info = read(archive)
    entries = json.loads((ROOT / "experiments/gate/jobs.json").read_text(encoding="utf-8"))
    if strange := {rid for rid, _ in done} - {e["release_id"] for e in entries}:
        raise ValueError(f"release_id không có trong jobs.json: {', '.join(sorted(strange))}")
    split = tomllib.loads((ROOT / "experiments/gate/split.toml").read_text(encoding="utf-8"))
    where = {name: (side, f) for side, families in split.items() for f, names in families.items() for name in names}
    stable = {e["contract"]: e for e in entries if e["release"].endswith("/stable.toml")}
    releases, todo = [], []
    for e in entries:
        if e is stable[e["contract"]]:
            continue
        r, scored = examine(e, stable[e["contract"]], *where[Path(e["release"]).stem], done, unfinished)
        releases.append(r)
        if usable(r) and r["label"] != "grey":
            todo.append((r, (r["name"], r["contract"], scored, reps or REPS)))
    with ProcessPoolExecutor() as pool:  # a process each: the full run takes minutes
        for (r, _), result in zip(todo, pool.map(curve, [args for _, args in todo]), strict=True):
            r["curve"] = result

    ok = [r for r in releases if usable(r)]
    changed = [r for r in ok if not r["identical"]]
    massive = [r for r in ok if "canary" in r["gates"]]
    replaced = [r for r in ok if r["gates_before"]]
    counts = table(ok, GATES)
    short = [
        {"release": f"{e['contract']}/{Path(e['release']).stem}", "split": s, "rows": len(done[e["release_id"], s])}
        for e in entries
        for s in e["splits"]
        if (e["release_id"], s) in done and len(done[e["release_id"], s]) != ROWS[s]
    ]
    checks = [(r["name"], r["canary"]["check"]) for r in massive if r["gates"]["canary"]["decision"] == "ROLLBACK"]
    times = [c["seconds"] for _, c in checks if c and c["verified"]]
    curves: dict = defaultdict(dict)
    for side in ("tune", "held-out"):
        for kind in ("bad", "good"):
            group = [r["curve"] for r in ok if (r["side"], r["label"]) == (side, kind)]
            curves[side][kind] = {}
            for n in map(str, SIZES):
                have = [c[n] for c in group if n in c]
                means = {g: fmean(c[g] for c in have) for g in have[0]} if have else {}
                curves[side][kind][n] = {"releases": len(have), **means}
    return {
        "run": info,
        "model": sorted({load_release(ROOT / e["release"]).model["file"] for e in stable.values()}),
        "complete": bool(info["finished"]) and not short and not any(r["missing"] for r in releases),
        "short": short,
        "reps": reps or REPS,
        "too_many_identical": sum(r["identical"] for r in ok) > 3,
        "versus": {g: versus(counts["held-out"]["repo"], counts["held-out"][g]) for g in ("alive", "ops", "mean")},
        "counts": counts,
        "counts_changed": table(changed, GATES),
        "counts_sure": table([r for r in ok if r["sure"]], GATES),
        "counts_before": table(ok, GATES, "gates_before") if replaced else None,
        "counts_by_output": {
            o: table([r for r in ok if r["output"] == o], GATES) for o in dict.fromkeys(r["output"] for r in releases)
        },
        "canary_counts": table(massive, LAYERS),
        "rollback": {
            "n": len(times),
            "median_s": median(times) if times else None,
            "max_s": max(times, default=None),
            "unverified": [name for name, c in checks if not (c and c["verified"])],
        },
        "curves": curves,
        "predictions": predictions(releases),
        "releases": releases,
    }


# --- the page


def num(x, digits=1):
    return "-" if x is None else f"{x:.{digits}f}".replace(".", ",")


def grid(head, rows):
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)])


def rate(k, n, interval):
    if not n:
        return "không có bản nào"
    return f"{k}/{n} = {num(100 * k / n)}% [{num(100 * interval[0])}; {num(100 * interval[1])}]"


def main_table(counts, names=GATES):
    head = ["", "Bắt đúng / bản xấu", "Bỏ sót", "Giữ lại (xấu)", "Chặn nhầm / bản tốt", "chặn nhầm khi tụt ≤ 0",
            "chặn nhầm khi 0 < tụt < 2", "Cho qua đúng", "Giữ lại (tốt)", "Gỡ vì vận hành, đúng"]  # fmt: skip
    return grid(head, [
        [names[g], rate(c["caught"], c["bad"], c["caught_95"]), c["missed"], c["held_bad"],
         rate(c["false_block"], c["false_block_n"], c["false_block_95"]),
         *(f"{k}/{n}" for k, n in c["false_block_by_drop"].values()), c["passed"], c["held_good"], c["ops_right"]]
        for g, c in counts.items()
    ])  # fmt: skip


def lost(r):
    return (
        "; ".join(f"`{m}` {num(d['drop'])} [{num(d['low'])}; {num(d['high'])}]" for m, d in r["drops"].items()) or "-"
    )


def verdict_of(r, gate):
    v = r["gates"].get(gate)
    return f"{v['decision']}" + (f" ({', '.join(v['reasons'])})" if v["reasons"] else "") if v else "thiếu"


def names_of(releases):
    return ", ".join(f"`{r['name']}`" for r in releases) or "không có"


def headline(report):
    held = report["counts"]["held-out"]
    if not held["repo"]["bad"] + held["repo"]["good"]:
        return ["Chưa có bản giữ kín nào đủ kết quả và có nhãn xấu hay tốt, nên chưa so được các cổng."]
    now = "" if report["complete"] else "Tạm tính trên phần đã có: "
    says = {
        "other": "**{g} thắng cổng của repo**",
        "trade": "**{g} và cổng của repo: đánh đổi**, mỗi bên hơn một mặt",
        "tie": "**{g} ngang cổng của repo**",
        "repo": "**Cổng của repo hơn {g}**",
    }
    c4, lines = held["repo"], []
    for kind, text in says.items():
        for g in ("mean", "ops", "alive"):
            if report["versus"][g] == kind:
                c = held[g]
                lines.append(
                    f"{now}{text.format(g=GATES[g])} trên phần giữ kín: bắt đúng {c['caught']}/{c['bad']} so với "
                    f"{c4['caught']}/{c4['bad']} của cổng repo, "
                    f"chặn nhầm {c['false_block']}/{c['false_block_n']} so với "
                    f"{c4['false_block']}/{c4['false_block_n']}."
                )
    lines.append("Đây là so số đếm trên ít bản, theo luật khoá trước khi chạy, không phải kết luận thống kê.")
    if c4["bad"] < 5:
        lines.append(f"Phần giữ kín chỉ có {c4['bad']} bản xấu theo nhãn thật: quá ít để kết luận về khả năng bắt lỗi.")
    return lines


def mistakes(report):
    parts = []
    for g, title in {**GATES, "canary": "Lớp canary (chỉ MASSIVE)", "both": "Cả hai lớp (chỉ MASSIVE)"}.items():
        wrong = [(r, outcome(r, g)) for r in report["releases"] if usable(r) and r["label"] and g in r["gates"]]
        wrong = [x for x in wrong if x[1] in ("missed", "false_block")]
        wrong.sort(key=lambda x: (x[0]["side"] != "held-out", x[1] != "missed"))
        kinds = [o for _, o in wrong]
        parts.append(f"### {title}: {kinds.count('missed')} bỏ sót, {kinds.count('false_block')} chặn nhầm")
        if wrong:
            parts.append(grid(
                ["Bản", "Phần", "Sai kiểu", "Tụt trên phần cho nhãn (95%)", "Nhãn chắc", "Tụt trên phần cho cổng",
                 "Kết luận"],
                [[f"`{r['name']}`", SIDES[r["side"]], "bỏ sót" if o == "missed" else "chặn nhầm", lost(r),
                  "có" if r["sure"] else "không", "; ".join(f"`{m}` {num(d)}" for m, d in r["gate_drops"].items()),
                  verdict_of(r, g)] for r, o in wrong],
            ))  # fmt: skip
    return parts


def render(report):
    run, releases, counts = report["run"], report["releases"], report["counts"]
    ok = [r for r in releases if usable(r)]
    missing = [r for r in releases if r["missing"]]
    parts = ["# Kết quả thí nghiệm cổng", *headline(report)]
    if run["pilot"]:
        parts.append("**LƯỢT CHẠY THỬ:** chỉ để tìm lỗi chạy, không phải kết quả.")
    if not report["complete"]:
        parts.append(
            f'**CHƯA ĐỦ KẾT QUẢ:** {len(missing)}/{len(releases)} bản còn thiếu dữ liệu, xem mục "Còn thiếu". '
            "Bản thiếu không nằm trong tỉ lệ nào."
        )
    parts.append(
        "Trang này sinh bằng `experiments/gate/analyze.py`. Mọi luật đếm đã khoá trước khi chạy ở "
        "[protocol.md](../experiments/gate/protocol.md); số đầy đủ ở [results.json](results.json)."
    )

    first = report["counts_changed"] if report["too_many_identical"] else counts
    parts += ["## Số chính: phần giữ kín", main_table(first["held-out"])]
    if report["too_many_identical"]:
        parts.append("Có hơn 3 bản cho output giống hệt bản cũ, vượt mức đã đăng ký: bảng trên **bỏ** các bản đó.")
    parts.append(
        "Trong ngoặc vuông là khoảng Wilson 95%. `HOLD` không tính là bắt đúng. Bản xám, bản không chạy được "
        "và bản thiếu dữ liệu không nằm trong bảng. N của chặn nhầm khác nhau "
        'giữa các cổng vì đã bỏ các ca "gỡ vì vận hành, đúng".'
    )

    same = [r for r in ok if r["identical"]]
    parts.append("## Các cách đếm khác")
    for title, c, sides in (
        ("Tính cả bản có output giống hệt", counts, SIDES if report["too_many_identical"] else ("tune", "all")),
        ("Bỏ các bản có output giống hệt", report["counts_changed"], SIDES),
        ("Chỉ các bản có nhãn chắc", report["counts_sure"], SIDES),
    ):
        parts += [
            x for s in sides for x in (f"### {title}, {SIDES[s]} ({c[s]['repo']['releases']} bản)", main_table(c[s]))
        ]
    parts.append(f"Bản có mọi output trên phần cho cổng giống hệt bản cũ: {names_of(same)}.")
    parts.append(
        "Mọi contract đạt `selftest` ở Phase 8 "
        "([ADR 0007](adr/0007-phase8-preregistration.md)), nên không có dòng bỏ contract nào."
    )

    parts.append("### Theo nhóm output, chỉ số đếm")
    for side in ("held-out", "tune"):
        parts.append(grid(
            [f"Phần {SIDES[side]}", *GATES.values()],
            [[f"`{o}`", *(f"bắt {c['caught']}/{c['bad']}, chặn nhầm {c['false_block']}/{c['false_block_n']}, "
                          f"giữ {c['held_bad'] + c['held_good']}" for c in t[side].values())]
             for o, t in report["counts_by_output"].items()],
        ))  # fmt: skip

    parts.append("## Cổng sai ở đâu")
    parts += mistakes(report)

    grey = [r for r in ok if r["label"] == "grey"]
    parts.append("## Vùng xám")
    parts.append(grid(["Bản", "Phần", "Tụt (95%)", *GATES.values()], [
        [f"`{r['name']}`", SIDES[r["side"]], lost(r), *(verdict_of(r, g) for g in GATES)] for r in grey
    ]) if grey else "Không có bản nào.")  # fmt: skip

    right = [(r, g) for r in ok for g in r["gates"] if outcome(r, g) == "ops_right"]
    parts.append("## Gỡ vì vận hành, đúng")
    parts.append(
        "Bản tốt về chất lượng nhưng vượt giới hạn độ trễ hoặc token trên phần cho nhãn, bị gỡ chỉ vì lý do đó."
    )
    names = {**GATES, **LAYERS, "repo": GATES["repo"]}
    parts.append("\n".join(f"- `{r['name']}`, {names[g]}: {verdict_of(r, g)}" for r, g in right) or "Không có bản nào.")

    parts.append("## Canary: 30 bản MASSIVE")
    for side in SIDES:
        c = report["canary_counts"][side]
        parts += [f"### {SIDES[side].capitalize()} ({c['repo']['releases']} bản)", main_table(c, LAYERS)]
    parts.append(
        "Cả ba dòng tính trên cùng các bản. Không có traffic mô phỏng; bản bị lớp offline chặn vẫn vào canary."
    )
    back = report["rollback"]
    if back["n"]:
        parts.append(
            f"**Thời gian rollback** (từ lúc kết luận tới khi gateway trả lời đủ các câu kiểm bằng bản cũ), "
            f"{back['n']} lần: trung vị {num(back['median_s'], 3)} giây, lớn nhất {num(back['max_s'], 3)} giây."
        )
    else:
        parts.append("**Thời gian rollback:** không có lần nào được xác nhận.")
    if back["unverified"]:
        parts.append(f"Rollback chưa được gateway xác nhận: {', '.join(f'`{n}`' for n in back['unverified'])}.")
    odd = [
        r for r in releases
        if r["canary"] and "canary" in r["gates"] and (
            "PAUSE" in r["canary"]["tries"] or r["canary"]["pauses"]
            or {"canary_down", "evaluator_error", "infra_unhealthy"} & set(r["gates"]["canary"]["reasons"]))
    ]  # fmt: skip
    parts.append("### Canary dừng vì vận hành")
    parts.append("\n".join(
        f"- `{r['name']}`: {' rồi '.join(r['canary']['tries'])}, {r['canary']['pauses']} lần tạm dừng, "
        f"kết luận {verdict_of(r, 'canary')}" for r in odd
    ) or "Không có ca nào.")  # fmt: skip

    parts.append("## Số câu và khả năng bắt lỗi")
    parts.append(
        f"Đây là **lấy mẫu lại** có hoàn lại từ kết quả đã ghi ({report['reps']} lần mỗi bản, mỗi n), "
        "không gọi model thêm. Mỗi ô là trung bình tỉ lệ `ROLLBACK` của các bản; `HOLD` không tính là bắt."
    )
    for side, kinds in report["curves"].items():
        for kind, points in kinds.items():
            what = "bắt được bản xấu" if kind == "bad" else "gỡ bản tốt"
            parts.append(f"### Phần {SIDES[side]}: tỉ lệ {what}")
            parts.append(grid(["n", "Số bản đủ câu", *(GATES[g] for g in DECIDING)], [
                [n, p["releases"], *(f"{num(100 * p[g])}%" if g in p else "không có bản nào" for g in DECIDING)]
                for n, p in points.items()
            ]))  # fmt: skip

    parts.append("## Từng bản")
    limit = {"ok": "trong", "over": "vượt", "unknown": "không xác định", None: "-"}
    parts.append(grid(
        ["Bản", "Phần", "Họ", "Contract", "n cổng / nhãn", "Lỗi bản mới (cổng / nhãn)",
         "Tụt trên phần cho nhãn (95%)", "Nhãn", "Chắc",
         "Giới hạn vận hành", *GATES.values(), "Canary"],
        [[f"`{r['name']}`", SIDES[r["side"]], r["family"], r["contract"],
          " / ".join(str(r["n"].get(k, "thiếu")) for k in ("gate", "truth")),
          " / ".join(str(r["errors"][k][1]) if k in r["errors"] else "thiếu" for k in ("gate", "truth")), lost(r),
          "không chạy được" if r["not_runnable"] else LABELS[r["label"]] if r["label"] else "thiếu",
          {True: "có", False: "không", None: "-"}[r["sure"]], limit[r["limits"]],
          *(verdict_of(r, g) for g in GATES),
          verdict_of(r, "canary") if r["massive"] and not r["not_runnable"] else "-"]
         for r in releases],
    ))  # fmt: skip
    away = [r for r in releases if r["other_session"]]
    parts.append(f"Bản đo khác phiên với bản cũ, nên `latency_up` của chúng là so khác phiên: {names_of(away)}.")
    shaky = [r for r in releases if "truth" in r["errors"] and r["errors"]["truth"][0] >= 0.05 * r["n"]["truth"]]
    parts.append(f"Nhãn đáng ngờ vì bản cũ lỗi từ 5% số câu cho nhãn trở lên: {names_of(shaky)}.")
    for text, family, kind in (
        ("Bản cố ý làm hỏng nhưng đo ra tốt", False, "good"),
        ("Bản vô hại nhưng đo ra xấu", True, "bad"),
    ):
        found = [r for r in ok if (r["family"] == "harmless", r["label"]) == (family, kind)]
        parts.append(f"{text}, và được tính theo số đo: {names_of(found)}.")

    parts.append("## Bản không chạy được")
    stuck = [r for r in releases if r["not_runnable"]]
    parts.append("Server từ chối cấu hình ở hai phiên. Cả bốn cổng `ROLLBACK`, nằm ngoài mọi tỉ lệ.")
    parts.append("\n".join(f"- `{r['name']}` ({SIDES[r['side']]})" for r in stuck) or "Không có bản nào.")

    parts.append("## Trước và sau khi chạy lại bản cũ")
    if before := report["counts_before"]:
        parts.append(
            "Bản cũ hỏng vì hạ tầng ở lần đầu, nên file chạy lại thay cho cả bốn cổng. Số chính là số **sau**."
        )
        parts.append(grid(["Bản", *(f"{g}, trước → sau" for g in GATES.values())], [
            [f"`{r['name']}`", *(f"{r['gates_before'][g]['decision']} → {r['gates'][g]['decision']}" for g in GATES)]
            for r in ok if r["gates_before"]
        ]))  # fmt: skip
        parts += [x for s in SIDES for x in (f"### Đếm theo file cũ, {SIDES[s]}", main_table(before[s]))]
    else:
        parts.append("Không có lần nào phải chạy lại.")
    paused = [r for r in ok if r["gates"]["repo"]["decision"] == "PAUSE"]
    parts.append(f"Vẫn `PAUSE` sau khi chạy lại, tính như `HOLD`: {names_of(paused)}.")

    parts.append("## So với dự đoán viết trước khi chạy")
    told = report["predictions"]
    fields = {"label": "nhãn", **{g: GATES[g] for g in DECIDING}}
    parts.append(
        "Đoán đúng: "
        + ", ".join(f"{t} {sum(p[k][0] == p[k][1] for p in told)}/{len(told)}" for k, t in fields.items())
        + "."
    )
    if off := [p for p in told if any(p[k][0] != p[k][1] for k in fields)]:
        parts.append(grid(["Bản", "Tụt nhiều nhất, đoán → đo", *(f"{t}, đoán → đo" for t in fields.values())], [
            [f"`{p['name']}`", f"{num(p['drop'][0], 0)} → {num(p['drop'][1])}",
             *("đúng" if p[k][0] == p[k][1] else f"{p[k][0]} → {p[k][1]}" for k in fields)] for p in off
        ]))  # fmt: skip

    parts.append("## Còn thiếu")
    lines = [f"- `{r['name']}` ({SIDES[r['side']]}): {', '.join(r['missing'])}" for r in missing]
    lines += [f"- `{s['release']}`, `{s['split']}`: {s['rows']}/{ROWS[s['split']]} câu" for s in report["short"]]
    if not run["finished"]:
        lines.append(f"- Lượt chạy chưa xong, còn {run['left']} việc.")
    parts.append("\n".join(lines) or "Không thiếu gì: 40 bản, đủ số câu đã đăng ký.")

    parts.append("## Điều kiện đo")
    parts.append(grid(["", ""], [
        ["Model của bản cũ", ", ".join(f"`{m}`" for m in report["model"])],
        ["llama.cpp", run["llama_cpp"] or "không rõ"],
        ["Commit của `protocol-v1`", run["protocol_v1"] or "không rõ"],
        ["SHA-256 của `results.zip`", run["sha256"]],
        *([f"Phiên {i}", f"{s['date']} (đồng hồ của máy chạy); GPU: {'; '.join(s['gpus'] or ['không rõ'])}; "
           f"build `{s['build']}`"]
          for i, s in enumerate(run["sessions"], 1)),
    ]))  # fmt: skip
    if len({(s["build"], s["protocol_v1"]) for s in run["sessions"]}) > 1:
        parts.append("**Các phiên không cùng build hoặc không cùng commit protocol.**")
    parts.append(f"Số cảnh báo của lượt chạy: {len(run['warnings'] or [])}, ghi ở `results.json`.")

    protocol = (ROOT / "experiments/gate/protocol.md").read_text(encoding="utf-8")
    parts += ["## Giới hạn đã biết", "Chép nguyên từ protocol, viết trước khi chạy."]
    parts.append(protocol.split("## Giới hạn đã biết\n")[1].split("\n## ")[0].strip())
    return "\n\n".join(parts) + "\n"


def main(archive, out=PAGE):
    out = Path(out).resolve()
    report = json.loads(json.dumps(analyze(archive), ensure_ascii=False))
    run = report["run"]
    if out == PAGE and (run["pilot"] or not run["protocol_v1"]):
        raise SystemExit("đây là lượt chạy thử hoặc dữ liệu giả, không ghi docs/results.md")
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    out.with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")
    out.write_text(render(report), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
