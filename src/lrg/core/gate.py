"""Offline gate: paired scores in, one of four decisions out. decide_scores never looks at model text."""

import json
from collections.abc import Sequence
from math import ceil
from statistics import fmean

from lrg.core.evaluators import evaluate
from lrg.core.stats import paired_interval, worse_p
from lrg.core.types import Contract, Failure, MetricResult, Row, ScoredPair, Verdict

ERROR_METRIC = "no_error"  # 1 = no error and no hard_fail
MAX_STABLE_ERRORS = 0.05
MIN_COVERAGE = 0.95  # with more numbers missing, the unseen rows could be the whole tail above p95
MIN_SLICE = 30


def _result(name, values, alpha):
    """values: (stable, candidate) per pair."""
    stable, candidate = zip(*values, strict=True)
    delta, low, high = paired_interval([c - s for s, c in values], alpha)
    return MetricResult(name, len(values), fmean(stable), fmean(candidate), delta, low, high)


def _values(pairs, metric):
    return [(p.stable.values[metric], p.candidate.values[metric]) for p in pairs]


def _p95(values):
    return sorted(values)[ceil(0.95 * len(values)) - 1]  # nearest rank, as in Phase 0


def _slow_or_long(contract, pairs):
    """(reasons to roll back, limits that cannot be checked because numbers are missing)."""
    answered = sum(not (p.stable_error or p.candidate_error) for p in pairs)
    up, notes = [], []
    for ratio, name, stat, numbers in (
        (contract.latency_p95_ratio, "latency", _p95, [(p.stable_latency_ms, p.candidate_latency_ms) for p in pairs]),
        (contract.tokens_ratio, "tokens", fmean, [(p.stable_tokens, p.candidate_tokens) for p in pairs]),
    ):
        if ratio is None:
            continue
        both = [(s, c) for s, c in numbers if s is not None and c is not None]
        if not both or len(both) < MIN_COVERAGE * answered:
            notes.append(f"no_{name}_data")
        if both and stat([c for _, c in both]) > ratio * stat([s for s, _ in both]):
            up.append(f"{name}_up")
    return up, notes


def _holm(deltas, alpha):
    """Names of the hypotheses rejected as "worse" with Holm's step-down procedure."""
    rejected = []
    for i, (p, name) in enumerate(sorted((worse_p(d), name) for name, d in deltas.items())):
        if p >= alpha / (len(deltas) - i):
            break
        rejected.append(name)
    return rejected


def decide_scores(
    contract: Contract,
    pairs: Sequence[ScoredPair],
    *,
    stable_id: str,
    candidate_id: str,
    anchor: Sequence[ScoredPair] | None = None,
    worse_level: float | None = None,
) -> Verdict:
    n, alpha = len(pairs), contract.alpha
    values = {m: _values(pairs, m) for m in contract.primary}
    errors = [
        (
            float(not (p.stable_error or p.stable.hard_fail)),
            float(not (p.candidate_error or p.candidate.hard_fail)),
        )
        for p in pairs
    ]
    metrics = tuple(_result(m, v, alpha) for m, v in [*values.items(), (ERROR_METRIC, errors)] if v)
    by_slice = {s: [p for p in pairs if s in p.slices] for s in contract.slices}
    sliced = {
        (s, m): _values(rows, m) for s, rows in by_slice.items() if len(rows) >= MIN_SLICE for m in contract.primary
    }
    slices = tuple(_result(f"{s}/{m}", v, alpha) for (s, m), v in sliced.items())

    def verdict(decision, reasons):
        return Verdict(decision, tuple(reasons), metrics, slices, n, contract.name, stable_id, candidate_id)

    if n and sum(p.stable_error for p in pairs) >= MAX_STABLE_ERRORS * n:
        return verdict("PAUSE", ["infra_unhealthy"])
    if n < contract.min_samples:
        return verdict("HOLD", ["too_few_samples"])

    level = alpha / (len(values) + 1) if worse_level is None else worse_level
    worse = [
        "errors_up" if name == ERROR_METRIC else f"worse:{name}"
        for name, v in [*values.items(), (ERROR_METRIC, errors)]
        if paired_interval([c - s for s, c in v], level)[2] < 0
    ]
    if worse:
        return verdict("ROLLBACK", worse)
    up, notes = _slow_or_long(contract, pairs)
    if up:
        return verdict("ROLLBACK", up + notes)
    if dropped := _holm({key: [c - s for s, c in v] for key, v in sliced.items()}, alpha):
        return verdict("HOLD", [*(f"slice_drop:{s}" for s in dict.fromkeys(s for s, _ in dropped)), *notes])
    if anchor is not None:
        # an anchor that failed or is short would be easy to beat
        if sum(p.stable_error for p in anchor) >= MAX_STABLE_ERRORS * len(anchor):
            return verdict("HOLD", ["infra_unhealthy", *notes])
        if len(anchor) < contract.min_samples:
            return verdict("HOLD", ["too_few_samples", *notes])
        low = {m: _result(m, _values(anchor, m), alpha).low for m in contract.primary}
        if far := [f"anchor_drop:{m}" for m in low if low[m] <= -contract.margin]:
            return verdict("HOLD", far + notes)
    # a stable release at or below the margin cannot drop by more than the margin, so passing would prove nothing
    unsure = [
        f"inconclusive:{r.name}"
        for r in metrics[: len(values)]
        if r.low <= -contract.margin or r.stable <= contract.margin
    ]
    if unsure or notes:
        return verdict("HOLD", unsure + notes)
    return verdict("PROMOTE", ["not_worse"])


def score_pairs(contract: Contract, pairs: list[tuple[Row, Row]]) -> list[ScoredPair]:
    return [
        ScoredPair(
            id=s.id,
            stable=evaluate(s, contract),
            candidate=evaluate(c, contract),
            stable_error=bool(s.error),
            candidate_error=bool(c.error),
            stable_latency_ms=s.latency_ms,
            candidate_latency_ms=c.latency_ms,
            stable_tokens=s.completion_tokens,
            candidate_tokens=c.completion_tokens,
            slices=s.slices,
        )
        for s, c in pairs
    ]


def decide(
    contract: Contract,
    pairs: list[tuple[Row, Row]],
    *,
    stable_id: str,
    candidate_id: str,
    anchor: list[tuple[Row, Row]] | None = None,
) -> Verdict:
    return decide_scores(
        contract,
        score_pairs(contract, pairs),
        stable_id=stable_id,
        candidate_id=candidate_id,
        anchor=None if anchor is None else score_pairs(contract, anchor),
    )


def _shown(row):
    calls = json.dumps(row.tool_calls, ensure_ascii=False) if row.tool_calls else ""
    return row.output or calls or row.error or ""


def find_failures(contract: Contract, pairs: list[tuple[Row, Row]], limit: int) -> list[Failure]:
    """Rows the candidate gets wrong and the stable release gets right."""
    failures = []
    for (s, c), p in zip(pairs, score_pairs(contract, pairs), strict=True):
        broke = p.candidate.hard_fail and not p.stable.hard_fail
        if broke or any(p.candidate.values[m] < p.stable.values[m] for m in contract.primary):
            failures.append(Failure(s.id, s.input, s.expected, _shown(s), _shown(c), p.candidate.reasons))
    return failures[:limit]
