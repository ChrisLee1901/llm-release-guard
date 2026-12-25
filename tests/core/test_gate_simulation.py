"""Error rates of the gate on simulated outcomes, fixed seed."""

import importlib.util
import random
from dataclasses import replace
from pathlib import Path

import pytest

from lrg.core.config import load_contract
from lrg.core.gate import decide_scores
from lrg.core.types import Score, ScoredPair

spec = importlib.util.spec_from_file_location("simulate_gate", Path(__file__).parents[2] / "scripts/simulate_gate.py")
assert spec and spec.loader
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


def test_no_change():
    r = sim.simulate(drop=0.0)
    assert r["ROLLBACK"] <= 0.07
    assert r["PROMOTE"] >= 0.85


def test_ten_point_drop_is_rolled_back():
    assert sim.simulate(drop=0.10)["ROLLBACK"] >= 0.99


def test_margin_drop_is_rarely_promoted():
    assert sim.simulate(drop=0.05)["PROMOTE"] <= 0.07


@pytest.mark.parametrize("change", [0.02, 0.20])
def test_two_metrics_no_change(change):
    assert sim.simulate(drop=0.0, metrics=2, change=change)["ROLLBACK"] <= 0.07


@pytest.mark.parametrize(
    "points, decision, reasons", [(2, "PROMOTE", ("not_worse",)), (4, "HOLD", ("anchor_drop:intent",))]
)
def test_drop_added_up_since_the_anchor(points, decision, reasons):
    """600 rows, 60 change (10%), net `points` lower. Each release equals the one before, so only the anchor sees it."""
    worse, better = 30 + 3 * points, 30 - 3 * points
    outcomes = [(1.0, 0.0)] * worse + [(0.0, 1.0)] * better + [(1.0, 1.0)] * 540
    random.Random(sim.SEED).shuffle(outcomes)

    def pair(i, stable, candidate):
        a, b = (Score(str(i), {"intent": v, "slots_f1": 1.0}) for v in (stable, candidate))
        return ScoredPair(str(i), a, b, False, False, None, None, None, None, ())

    anchor = [pair(i, *o) for i, o in enumerate(outcomes)]
    contract = load_contract(Path(__file__).parents[2] / "contracts/massive-json.toml")
    contract = replace(contract, latency_p95_ratio=None, tokens_ratio=None)
    pairs = [replace(p, stable=p.candidate) for p in anchor]
    v = decide_scores(contract, pairs, anchor=anchor, stable_id="s", candidate_id="c")
    assert (v.decision, v.reasons) == (decision, reasons)


def test_how_often_the_anchor_rule_holds():
    # the rates in docs/adr/0006-anchor.md: a drop of exactly 2 or 4 points is above, decided one way only
    assert 0.70 <= sim.simulate(drop=0.02, anchor=True)["PROMOTE"] <= 0.80
    assert 0.76 <= sim.simulate(drop=0.04, anchor=True)["HOLD"] <= 0.86
    assert sim.simulate(drop=0.05, anchor=True)["PROMOTE"] <= 0.07
