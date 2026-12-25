import random
from collections import Counter
from typing import Any

import pytest

from lrg.core.canary import decide_look, unpaired_worse
from lrg.core.types import Contract, Score, ScoredPair


def contract(**kw: Any) -> Contract:
    base: dict[str, Any] = dict(
        name="c",
        family="exact",
        margin=0.05,
        alpha=0.05,
        min_samples=300,
        primary=("match",),
        slices=(),
        latency_p95_ratio=None,
        tokens_ratio=None,
        options={},
        known_bad=None,
    )
    return Contract(**{**base, **kw})


def pair(i, stable=1.0, candidate=1.0, *, error=(False, False), lat=(None, None), slices=()):
    return ScoredPair(
        id=str(i),
        stable=Score(str(i), {"match": stable}, error[0]),
        candidate=Score(str(i), {"match": candidate}, error[1]),
        stable_error=error[0],
        candidate_error=error[1],
        stable_latency_ms=lat[0],
        candidate_latency_ms=lat[1],
        stable_tokens=None,
        candidate_tokens=None,
        slices=slices,
    )


def pairs(drops=0, gains=0, n=300, **kw: Any):
    return [
        pair(i, *((1.0, 0.0) if i < drops else (0.0, 1.0) if i < drops + gains else (1.0, 1.0)), **kw) for i in range(n)
    ]


def look(p, k, c=None):
    return decide_look(c or contract(), p, k, stable_id="s", candidate_id="k")


@pytest.mark.parametrize("k", [1, 2])
def test_early_looks_only_pause_or_roll_back(k):
    assert look(pairs(), k) is None
    assert look(pairs(drops=22, gains=16), k) is None  # inconclusive waits
    assert look(pairs(n=50), k) is None
    assert look(pairs(lat=(100, 900)), k, contract(latency_p95_ratio=1.5)) is None
    v = look(pairs(drops=30), k)
    assert v and (v.decision, v.reasons, v.n) == ("ROLLBACK", ("worse:match",), 300)
    v = look([pair(i, 1.0, float(i >= 40), error=(False, i < 40)) for i in range(300)], k)
    assert v and v.decision == "ROLLBACK" and "errors_up" in v.reasons


@pytest.mark.parametrize("k", [1, 2])
def test_early_looks_need_100_pairs_to_roll_back(k):
    assert look([], k) is None
    assert look(pairs(drops=40, n=99), k) is None
    assert look(pairs(drops=40, n=100), k) is not None
    v = look([pair(i, error=(True, True)) for i in range(50)], k)
    assert v and v.decision == "PAUSE"


@pytest.mark.parametrize("k", [1, 2, 3])
def test_stable_errors_pause_at_every_look(k):
    v = look([pair(i, error=(i < 15, i < 15)) for i in range(300)], k)
    assert v and (v.decision, v.reasons) == ("PAUSE", ("infra_unhealthy",))


def test_worse_uses_a_third_of_alpha():
    # 300 rows, one-way drops: 9 give z = 3.05; 4 give z = 2.0, enough for alpha/2 (offline) but not for alpha/3/2
    assert look(pairs(drops=9), 1) is not None
    assert look(pairs(drops=4), 1) is None
    v = look(pairs(drops=4), 3)
    assert v and v.decision == "PROMOTE"


@pytest.mark.parametrize(
    "p, c, decision, reason",
    [
        (pairs(), {}, "PROMOTE", "not_worse"),
        (pairs(drops=30), {}, "ROLLBACK", "worse:match"),
        (pairs(drops=22, gains=16), {}, "HOLD", "inconclusive:match"),
        (pairs(n=50), {}, "HOLD", "too_few_samples"),
        (pairs(lat=(100, 900)), {"latency_p95_ratio": 1.5}, "ROLLBACK", "latency_up"),
        (
            [pair(i, 1.0, float(i >= 15), slices=("a",)) for i in range(40)]
            + [pair(i, float(i >= 55), 1.0) for i in range(40, 300)],
            {"slices": ("a",)},
            "HOLD",
            "slice_drop:a",
        ),
    ],
)
def test_last_look_applies_the_offline_rules(p, c, decision, reason):
    v = look(p, 3, contract(**c))
    assert v and v.decision == decision
    assert reason in v.reasons


@pytest.mark.parametrize(
    "counts, alpha, worse",
    [
        ((0, 0, 0, 50), 0.05, False),
        ((5, 50, 0, 0), 0.05, False),
        ((0, 50, 0, 50), 0.05, False),
        ((1, 50, 0, 50), 0.05, False),
        ((5, 5, 0, 5), 0.01, True),  # p = 1/252
        ((5, 5, 0, 5), 0.003, False),
        ((30, 100, 2, 1000), 0.01 / 3, True),
        ((0, 100, 30, 100), 0.05, False),  # better is not worse
    ],
)
def test_unpaired_worse(counts, alpha, worse):
    bad_c, n_c, bad_s, n_s = counts
    assert unpaired_worse(bad_c, n_c, bad_s, n_s, alpha) is worse


def simulate(drop, change=0.10, reps=800):
    """Share of each final decision over three looks of 300 new probe pairs each."""
    flips = ((1.0, 0.0), (0.0, 1.0), (1.0, 1.0))  # got worse, got better, unchanged
    rows = [pair("x", *f) for f in flips]
    odds = ((change + drop) / 2, (change - drop) / 2, 1 - change)
    rng = random.Random(20261225)
    seen = Counter()
    for _ in range(reps):
        probes = rng.choices(rows, odds, k=900)
        for k in (1, 2, 3):
            if v := look(probes[: 300 * k], k):
                seen[v.decision] += 1
                break
    assert seen.total() == reps
    return {d: seen[d] / reps for d in ("PROMOTE", "HOLD", "ROLLBACK")}


def test_simulation_no_change():
    r = simulate(0.0)
    assert r["ROLLBACK"] <= 0.07
    assert r["PROMOTE"] >= 0.90


def test_simulation_ten_point_drop():
    assert simulate(0.10)["ROLLBACK"] >= 0.99


@pytest.mark.parametrize("counts", [(-1, 5, 0, 5), (6, 5, 0, 5), (0, 5, -1, 5), (0, 5, 6, 5), (1, 0, 0, 5)])
def test_unpaired_worse_rejects_impossible_counts(counts):
    bad_c, n_c, bad_s, n_s = counts
    with pytest.raises(ValueError):
        unpaired_worse(bad_c, n_c, bad_s, n_s, 0.05)


def test_unpaired_worse_without_traffic():
    assert unpaired_worse(0, 0, 0, 0, 0.05) is False
