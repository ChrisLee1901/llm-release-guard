from typing import Any

import pytest

from lrg.core.gate import decide_scores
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


def pair(
    i,
    stable=1.0,
    candidate=1.0,
    *,
    hard=(False, False),
    error=(False, False),
    lat=(None, None),
    tok=(None, None),
    slices=(),
):
    return ScoredPair(
        id=str(i),
        stable=Score(str(i), {"match": stable}, hard[0] or error[0]),
        candidate=Score(str(i), {"match": candidate}, hard[1] or error[1]),
        stable_error=error[0],
        candidate_error=error[1],
        stable_latency_ms=lat[0],
        candidate_latency_ms=lat[1],
        stable_tokens=tok[0],
        candidate_tokens=tok[1],
        slices=slices,
    )


def pairs(drops=0, gains=0, n=300, **kw: Any):
    return [
        pair(i, *((1.0, 0.0) if i < drops else (0.0, 1.0) if i < drops + gains else (1.0, 1.0)), **kw) for i in range(n)
    ]


def decide(p, c=None, anchor=None):
    v = decide_scores(c or contract(), p, stable_id="s", candidate_id="k", anchor=anchor)
    assert v.reasons
    return v


@pytest.mark.parametrize(
    "p, decision, reason",
    [
        (pairs(drops=30), "ROLLBACK", "worse:match"),
        (pairs(drops=22, gains=16), "HOLD", "inconclusive:match"),
        (pairs(), "PROMOTE", "not_worse"),
        (pairs(n=50), "HOLD", "too_few_samples"),
        ([pair(i, error=(i < 30, i < 30)) for i in range(300)], "PAUSE", "infra_unhealthy"),
        ([pair(i, 1.0, float(i >= 40), error=(False, i < 40)) for i in range(300)], "ROLLBACK", "errors_up"),
    ],
)
def test_rules(p, decision, reason):
    v = decide(p)
    assert v.decision == decision
    assert reason in v.reasons


def test_stable_hard_fail_is_not_an_outage():
    v = decide([pair(i, hard=(i < 30, i < 30)) for i in range(300)])
    assert v.decision == "PROMOTE"


def test_one_slice_drops_while_the_average_holds():
    p = [pair(i, 1.0, float(i >= 15), slices=("a",)) for i in range(40)]
    p += [pair(i, float(i >= 55), 1.0, slices=("b",)) for i in range(40, 300)]
    v = decide(p, contract(slices=("a", "b")))
    assert (v.decision, v.reasons) == ("HOLD", ("slice_drop:a",))
    assert [m.name for m in v.slices] == ["a/match", "b/match"]
    assert v.metrics[0].delta == 0


def test_slices_under_30_rows_are_not_tested():
    p = [pair(i, 1.0, 0.0, slices=("a",)) for i in range(10)] + pairs(gains=10, n=290)
    assert decide(p, contract(slices=("a",))).decision == "PROMOTE"


@pytest.mark.parametrize(
    "limit, field, reason",
    [("latency_p95_ratio", "lat", "latency_up"), ("tokens_ratio", "tok", "tokens_up")],
)
def test_limits(limit, field, reason):
    c = contract(**{limit: 1.5})
    kw: dict[str, Any] = {field: (100, 200)}
    v = decide(pairs(**kw), c)
    assert (v.decision, v.reasons) == ("ROLLBACK", (reason,))
    assert decide(pairs(**dict[str, Any]({field: (100, 140)})), c).decision == "PROMOTE"
    kw = {field: (100, None)}
    missing = f"no_{'latency' if field == 'lat' else 'tokens'}_data"
    # a limit in the contract that cannot be checked is missing evidence, also when a few numbers did arrive
    for p in (pairs(**kw), [*pairs(n=200, **dict[str, Any]({field: (100, 100)})), *pairs(n=100, **kw)]):
        v = decide(p, c)
        assert (v.decision, v.reasons) == ("HOLD", (missing,))
    # failed calls have no numbers and are judged by the error metric instead
    p = [*pairs(n=296, **dict[str, Any]({field: (100, 100)})), *(pair(i, error=(True, True)) for i in range(4))]
    assert decide(p, c).decision == "PROMOTE"


def test_p95_is_nearest_rank_over_pairs_with_both_numbers():
    p = [pair(i, lat=(100, 100 if i < 285 else 1000)) for i in range(300)]
    assert decide(p, contract(latency_p95_ratio=1.5)).decision == "PROMOTE"
    p = [pair(i, lat=(100, 100 if i < 284 else 1000)) for i in range(300)]
    assert decide(p, contract(latency_p95_ratio=1.5)).decision == "ROLLBACK"


def test_anchor():
    v = decide(pairs(), anchor=pairs(drops=10))
    assert (v.decision, v.reasons) == ("HOLD", ("anchor_drop:match",))
    assert decide(pairs(), anchor=pairs()).decision == "PROMOTE"


@pytest.mark.parametrize("right", [0, 15])
def test_a_stable_release_that_is_almost_always_wrong_proves_nothing(right):
    v = decide([pair(i, float(i < right), float(i < right)) for i in range(300)])
    assert (v.decision, v.reasons) == ("HOLD", ("inconclusive:match",))


def test_a_broken_or_small_anchor_proves_nothing():
    broken = [pair(i, 0.0, 1.0, error=(True, False)) for i in range(300)]
    assert (v := decide(pairs(), anchor=broken)).decision == "HOLD"
    assert v.reasons == ("infra_unhealthy",)
    assert decide(pairs(), anchor=pairs(n=299)).reasons == ("too_few_samples",)
