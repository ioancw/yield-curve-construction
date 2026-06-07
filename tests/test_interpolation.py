"""Tests for the interpolated yield curve."""

import numpy as np
import pytest

from src.interpolation_methods import InterpolatedYieldCurve


NODE_TIMES = np.array([0.5, 1, 2, 3, 5, 7, 10, 15, 20, 30])
NODE_YIELDS = np.array(
    [0.025, 0.028, 0.032, 0.035, 0.038, 0.040, 0.042, 0.043, 0.044, 0.045]
)


@pytest.mark.parametrize("method", ["linear", "cubic", "natural"])
def test_curve_passes_through_nodes(method):
    """Interpolation must reproduce the input yields at the node points."""
    curve = InterpolatedYieldCurve(NODE_TIMES, NODE_YIELDS, method=method)
    for t, y in zip(NODE_TIMES, NODE_YIELDS):
        assert curve.yield_at_time(t) == pytest.approx(y, abs=1e-9)


@pytest.mark.parametrize("method", ["linear", "cubic", "natural"])
def test_discount_factors_are_monotonic(method):
    """With positive yields, discount factors strictly decrease in time."""
    curve = InterpolatedYieldCurve(NODE_TIMES, NODE_YIELDS, method=method)
    times = np.linspace(0.1, 30, 100)
    dfs = curve.discount_factors(times)
    assert np.all(np.diff(dfs) < 0)
    assert curve.discount_factor(0.0) == pytest.approx(1.0)


def test_forward_rate_consistent_with_discount_factors():
    curve = InterpolatedYieldCurve(NODE_TIMES, NODE_YIELDS, method="cubic")
    t0, t1 = 2.0, 2.25
    expected = (curve.discount_factor(t0) / curve.discount_factor(t1) - 1.0) / (t1 - t0)
    assert curve.forward_rate(t0, t1) == pytest.approx(expected, rel=1e-12)


def test_unknown_method_raises():
    with pytest.raises(ValueError):
        InterpolatedYieldCurve(NODE_TIMES, NODE_YIELDS, method="quadratic")
