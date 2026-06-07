"""Tests for the piecewise (segmented) yield curve."""

import numpy as np
import pytest

from src.piecewise_interpolation import (
    PiecewiseYieldCurve,
    create_meeting_date_curve_segment,
    create_swap_curve_segment,
)


def _make_piecewise():
    meeting_dates = np.linspace(0.125, 2.0, 8)
    meeting_forwards = np.array(
        [0.0500, 0.0525, 0.0540, 0.0550, 0.0555, 0.0558, 0.0560, 0.0560]
    )
    swap_maturities = np.array([2.0, 3.0, 5.0, 7.0, 10.0, 30.0])
    swap_yields = np.array([0.0560, 0.0565, 0.0570, 0.0572, 0.0574, 0.0577])

    short = create_meeting_date_curve_segment(meeting_dates, meeting_forwards)
    long = create_swap_curve_segment(swap_maturities, swap_yields)
    return PiecewiseYieldCurve([short, long])


def test_discount_factor_boundary_conditions():
    curve = _make_piecewise()
    assert curve.discount_factor(0.0) == pytest.approx(1.0)
    # Discount factors decrease with maturity.
    times = np.linspace(0.2, 10, 50)
    dfs = curve.discount_factors(times)
    assert np.all(np.diff(dfs) < 0)


def test_forward_segment_returns_interpolated_forward():
    """Inside the forward-rate segment, forward_rate() reads the interpolated
    forward directly rather than differentiating discount factors."""
    curve = _make_piecewise()
    # At a node in the short (forward) segment the value equals the node forward.
    assert curve.forward_rate(0.125) == pytest.approx(0.0500, abs=1e-9)


def test_front_stub_is_discounted():
    """Regression: the [0, first_node] stub must be discounted using the first
    forward (flat back to t=0), so short-dated zero yields equal that forward
    rather than collapsing toward 0."""
    curve = _make_piecewise()
    first_fwd = 0.0500  # first meeting forward in _make_piecewise()
    for t in (0.02, 0.05, 0.10):
        assert curve.forward_rate(t) == pytest.approx(first_fwd, abs=1e-9)
        assert curve.yield_at_time(t) == pytest.approx(first_fwd, abs=2e-4)


def test_gap_between_segments_raises():
    short = create_meeting_date_curve_segment(
        np.array([0.125, 1.0]), np.array([0.05, 0.055])
    )
    long = create_swap_curve_segment(
        np.array([2.0, 5.0]), np.array([0.056, 0.057])
    )  # starts at 2.0, leaving a gap after 1.0
    with pytest.raises(ValueError):
        PiecewiseYieldCurve([short, long])
