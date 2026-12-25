"""Canary decisions at three looks, and the test for unpaired live traffic. Standard library only."""

from collections.abc import Sequence
from dataclasses import replace
from math import comb
from typing import Literal

from lrg.core.gate import decide_scores
from lrg.core.types import Contract, ScoredPair, Verdict


def decide_look(
    contract: Contract,
    pairs: Sequence[ScoredPair],
    look: Literal[1, 2, 3],
    *,
    stable_id: str,
    candidate_id: str,
) -> Verdict | None:
    """Verdict on all probe pairs collected so far; None means go on to the next look (never at look 3)."""
    level = contract.alpha / 3 / (len(contract.primary) + 1)
    if look < 3:  # only "stable is broken" and "clearly worse" may end a canary early
        # under 100 pairs the normal approximation is not to be trusted, so wait
        contract = replace(contract, min_samples=100, latency_p95_ratio=None, tokens_ratio=None)
    v = decide_scores(contract, pairs, stable_id=stable_id, candidate_id=candidate_id, worse_level=level)
    return v if look == 3 or v.decision in ("PAUSE", "ROLLBACK") else None


def unpaired_worse(bad_c: int, n_c: int, bad_s: int, n_s: int, alpha: float) -> bool:
    """Is the canary's bad-rate higher than stable's? One-sided Fisher exact test.

    Exact given the total number of bad requests, so it stays conservative at small and zero counts,
    where a normal approximation would not.
    """
    if not (0 <= bad_c <= n_c and 0 <= bad_s <= n_s):
        raise ValueError(f"need 0 <= bad <= n, got {bad_c}/{n_c} and {bad_s}/{n_s}")
    if not n_c or not n_s:
        return False
    # shortcut: exact big integers, up to `bad` terms of `n` digits; past about 100k requests use a normal test
    bad = bad_c + bad_s
    tail = sum(comb(n_c, k) * comb(n_s, bad - k) for k in range(bad_c, min(bad, n_c) + 1))
    return tail / comb(n_c + n_s, bad) < alpha
