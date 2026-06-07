"""Tests for analytical swap sensitivities."""

import numpy as np
import pytest

from src.swap_basics import create_annual_leg, create_quarterly_leg
from src.libor_swaps import LiborCurve, LiborSwap, calculate_par_swap_rate_libor
from src.swap_sensitivities import SwapSensitivityCalculator, calculate_pv01


def _par_swap(rate=0.04, maturity=5):
    curve = LiborCurve(rate=rate)
    fixed = create_annual_leg(0, maturity)
    floating = create_quarterly_leg(0, maturity)
    par_rate = calculate_par_swap_rate_libor(fixed, floating, curve)
    return LiborSwap(fixed, floating, par_rate, curve), par_rate


def test_analytic_pv01_matches_finite_difference():
    """Analytic PV01 (eq. 14-15) should agree with a central finite-difference
    bump of the LIBOR curve."""
    swap, par_rate = _par_swap()
    fixed, floating = swap.fixed_leg, swap.floating_leg

    pv01_analytic = calculate_pv01(swap, "libor")

    up = LiborSwap(fixed, floating, par_rate, LiborCurve(rate=0.04 + 1e-4))
    down = LiborSwap(fixed, floating, par_rate, LiborCurve(rate=0.04 - 1e-4))
    pv01_fd = (up.pv_payer_swap() - down.pv_payer_swap()) / 2

    assert pv01_analytic == pytest.approx(pv01_fd, rel=0.05)


def test_annuity_sensitivity_matches_accruals():
    swap, _ = _par_swap()
    calc = SwapSensitivityCalculator(swap)
    sens = calc.annuity_sensitivity_to_funding_curve()
    np.testing.assert_allclose(sens.values, swap.fixed_leg.accrual_fractions)


def test_par_rate_sensitivity_times_are_sorted():
    swap, _ = _par_swap()
    calc = SwapSensitivityCalculator(swap)
    sens = calc.par_swap_rate_sensitivity_to_funding_curve()
    assert np.all(np.diff(sens.times) >= 0)
