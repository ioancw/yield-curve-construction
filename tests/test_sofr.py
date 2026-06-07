"""Tests for SOFR curve mechanics and bootstrapping."""

import numpy as np
import pytest

from src.swap_basics import create_annual_leg, create_quarterly_leg
from src.interpolation_methods import InterpolatedYieldCurve
from src.sofr_curves import (
    SOFRCurve,
    SOFRFuture,
    SOFRSwap,
    SOFRCurveBootstrapper,
    value_sofr_swap,
    calculate_par_sofr_swap_rate,
)


def _make_curve():
    times = np.array([0.25, 0.5, 1, 2, 3, 5, 7, 10, 30])
    yields = np.array([0.050, 0.049, 0.047, 0.045, 0.044, 0.043, 0.042, 0.041, 0.040])
    return SOFRCurve(InterpolatedYieldCurve(times, yields, method="cubic"))


def test_par_sofr_swap_has_near_zero_pv():
    curve = _make_curve()
    fixed = create_annual_leg(0, 5)
    floating = create_quarterly_leg(0, 5)

    par_rate = calculate_par_sofr_swap_rate(fixed, floating, curve)
    swap = SOFRSwap(5.0, par_rate, fixed, floating)

    # Loop-based float PV vs simplified par rate agree to tight tolerance.
    assert abs(value_sofr_swap(swap, curve)) < 1e-6


def test_compounded_rate_equals_forward_from_discount_factors():
    curve = _make_curve()
    t0, t1 = 1.0, 1.25
    expected = (curve.discount_factor(t0) / curve.discount_factor(t1) - 1.0) / (t1 - t0)
    assert curve.compounded_rate(t0, t1) == pytest.approx(expected, rel=1e-12)


def test_sofr_future_implied_rate():
    fut = SOFRFuture("SR3X", 0.25, 0.50, 95.00, 3)
    assert fut.implied_rate == pytest.approx(0.05)
    assert fut.period_length == pytest.approx(0.25)


def test_bootstrap_reprices_instruments():
    """The bootstrapped curve should price every input instrument to ~0."""
    futures = [
        SOFRFuture(f"SR3M{i}", 0.25 * i, 0.25 * (i + 1), 95.0 + 0.05 * i, 3)
        for i in range(1, 9)
    ]
    maturities = [3, 5, 7, 10, 30]
    rates = [0.0430, 0.0420, 0.0415, 0.0410, 0.0400]
    swaps = [
        SOFRSwap(float(m), r, create_annual_leg(0, m), create_quarterly_leg(0, m))
        for m, r in zip(maturities, rates)
    ]

    bootstrapper = SOFRCurveBootstrapper(futures, swaps, interpolation="cubic")
    curve, info = bootstrapper.bootstrap(verbose=False)

    # Finite-difference Newton plateaus near the Jacobian-epsilon floor (~1e-10).
    assert info["max_pv"][-1] < 1e-9
    for swap in swaps:
        assert abs(value_sofr_swap(swap, curve)) < 1e-8
