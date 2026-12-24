"""Intervals on paired score differences (candidate - stable), standard library only."""

from collections.abc import Sequence
from math import fsum, sqrt
from statistics import NormalDist

NORMAL = NormalDist()


def _mean_se(deltas):
    n = len(deltas)
    if not n:
        raise ValueError("không có cặp nào để so")
    mean = fsum(deltas) / n
    # the floor of 1 keeps all-ties data from giving an interval of width 0
    return mean, sqrt(max(fsum((d - mean) ** 2 for d in deltas), 1.0)) / n


def paired_interval(deltas: Sequence[float], alpha: float) -> tuple[float, float, float]:
    """(mean, low, high) with alpha on each side."""
    # shortcut: normal approximation, needs min_samples >= 100; for smaller n switch to an exact test
    mean, se = _mean_se(deltas)
    half = NORMAL.inv_cdf(1 - alpha) * se
    return mean, mean - half, mean + half


def worse_p(deltas: Sequence[float]) -> float:
    """One-sided p-value of "not worse": p < alpha exactly when paired_interval(deltas, alpha) has high < 0."""
    mean, se = _mean_se(deltas)
    return NORMAL.cdf(mean / se)
