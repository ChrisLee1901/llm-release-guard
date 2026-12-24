"""Scores, paired intervals, verdicts and GO thresholds (stdlib only), for the notebook and scripts/analyze_phase0.py."""

import json
import math
from collections import Counter
from statistics import NormalDist, fmean

from data import norm

ALPHA, MARGIN, RATIO = 0.05, 0.05, 1.5
ORDER = ["GO", "ADJUST", "NO-GO"]


def parse_output(text, labels):
    """The answer when it has exactly the asked shape and a known intent, else None."""
    try:
        d = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(d, dict) or set(d) != {"intent", "slots"} or not isinstance(d["slots"], dict):
        return None
    lists = all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in d["slots"].values())
    return d if lists and isinstance(d["intent"], str) and d["intent"] in labels else None


def f1(hits, total):
    return 2 * hits / total if total else 1.0


def score(row, expected, labels):
    """row: a result row, or None when it was never run. Everything that is not a valid answer scores 0."""
    answer = parse_output((row or {}).get("output"), labels)
    want, got = (Counter((k, norm(v).strip()) for k, vs in d["slots"].items() for v in vs)
                 for d in (expected, answer or {"slots": {}}))
    hits, total = (want & got).total(), want.total() + got.total()
    intent = float(answer is not None and answer["intent"] == expected["intent"])
    slots_f1 = f1(hits, total) if answer else 0.0
    return {
        "intent": intent, "slots_f1": slots_f1, "exact": float(intent == slots_f1 == 1), "ok": float(answer is not None),
        "hits": hits, "total": total, "missing": row is None, "error": bool(row and (row.get("error") or row.get("failed"))),
        "latency_ms": (row or {}).get("latency_ms"), "tokens": (row or {}).get("completion_tokens"),
    }


def numbers(scores, key):
    return [s[key] for s in scores if s[key] is not None]


def percentile(values, q):
    return sorted(values)[math.ceil(q * len(values)) - 1] if values else None


def summary(scores):
    latency, tokens = numbers(scores, "latency_ms"), numbers(scores, "tokens")
    return {
        "n": sum(not s["missing"] for s in scores), "errors": sum(s["error"] for s in scores),
        "intent": fmean(s["intent"] for s in scores), "exact": fmean(s["exact"] for s in scores),
        "slots_f1": f1(sum(s["hits"] for s in scores), sum(s["total"] for s in scores)),  # micro
        "slots_row": fmean(s["slots_f1"] for s in scores), "json": fmean(s["ok"] for s in scores),
        "p50": percentile(latency, 0.5), "p95": percentile(latency, 0.95), "tokens": fmean(tokens) if tokens else None,
    }


def paired_interval(deltas, alpha):
    """(mean, low, high), alpha on each side: Task 2.1."""
    # shortcut: normal approximation, needs n >= 100; use an exact test for smaller n
    n = len(deltas)
    if not n:
        raise ValueError("no pairs")
    mean = fmean(deltas)
    half = NormalDist().inv_cdf(1 - alpha) * math.sqrt(max(sum((d - mean) ** 2 for d in deltas), 1)) / n
    return mean, mean - half, mean + half


def verdict(stable, candidate, primary, divide=True):
    """Rules 3, 4 and 7 of Task 2.2 on aligned scores. divide=False: alpha is not split over the metrics (information only)."""
    metrics = [*primary, "ok"]  # ok = no error and no hard_fail
    deltas = {m: [c[m] - s[m] for s, c in zip(stable, candidate, strict=True)] for m in metrics}
    level = ALPHA / len(metrics) if divide else ALPHA
    intervals = {m: paired_interval(d, level) for m, d in deltas.items()}
    out = {"intervals": intervals}
    if any(s["missing"] for s in [*stable, *candidate]):
        return {**out, "decision": "HOLD", "reasons": ["incomplete"]}
    reasons = ["errors_up" if m == "ok" else f"worse:{m}" for m, (_, _, high) in intervals.items() if high < 0]
    for key, reason, stat in (("latency_ms", "latency_up", lambda v: percentile(v, 0.95)), ("tokens", "tokens_up", fmean)):
        a, b = numbers(stable, key), numbers(candidate, key)
        if a and b and stat(b) > RATIO * stat(a):
            reasons.append(reason)
    if reasons:
        return {**out, "decision": "ROLLBACK", "reasons": reasons}
    unsure = [f"inconclusive:{m}" for m in primary if paired_interval(deltas[m], ALPHA)[1] <= -MARGIN]
    return {**out, "decision": "HOLD" if unsure else "PROMOTE", "reasons": unsure or ["not_worse"]}


def changed(first, second, labels):
    """Share of rows whose parsed output differs; an output that cannot be parsed is compared as text."""
    def key(row):
        return parse_output(row.get("output"), labels) or row.get("output")

    ids = first.keys() | second.keys()
    return fmean(key(first.get(i, {})) != key(second.get(i, {})) for i in ids) if ids else None


def grade(value, go, adjust, low=False):
    if value is None:
        return "NO-GO"
    if low:
        value, go, adjust = -value, -go, -adjust
    return "GO" if value >= go else "ADJUST" if value >= adjust else "NO-GO"


def worst(grades):
    return max(grades, key=ORDER.index)


def grade_cell(cell):
    return {"intent": grade(cell["intent"], 0.65, 0.45), "json": grade(cell["json"], 0.98, 0),
            "p50": grade(cell["p50"], 1500, 3000, low=True)}


def select(cells):
    """Smallest model among the cells that pass everything, else the best cell that is not NO-GO. Ties: the first one."""
    grades = [worst(grade_cell(c).values()) for c in cells]
    passed = [c for c, g in zip(cells, grades, strict=True) if g == "GO"]
    if passed:
        size = min(c["size"] for c in passed)
        return max((c for c in passed if c["size"] == size), key=lambda c: c["intent"]), "GO"
    usable = [c for c, g in zip(cells, grades, strict=True) if g == "ADJUST"]
    return (max(usable, key=lambda c: c["intent"]), "ADJUST") if usable else (None, "NO-GO")
