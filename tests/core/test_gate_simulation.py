"""Error rates of the gate on simulated outcomes, fixed seed."""

import importlib.util
from pathlib import Path

import pytest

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
