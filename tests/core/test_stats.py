import pytest

from lrg.core.stats import paired_interval


@pytest.mark.parametrize(
    "drops, gains, expected",
    [
        (0, 0, (0, -0.0055, 0.0055)),
        (30, 0, (-0.1, None, -0.0715)),
        (22, 16, (-0.02, -0.0537, 0.0137)),
    ],
)
def test_paired_interval(drops, gains, expected):
    deltas = [-1.0] * drops + [1.0] * gains + [0.0] * (300 - drops - gains)
    for got, want in zip(paired_interval(deltas, 0.05), expected, strict=True):
        if want is not None:
            assert got == pytest.approx(want, abs=1e-3)


def test_no_pairs():
    with pytest.raises(ValueError):
        paired_interval([], 0.05)
