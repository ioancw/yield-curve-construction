"""Tests for LIBOR swap valuation and par-rate formulas."""

import numpy as np
import pytest

from src.swap_basics import DiscountCurve, create_annual_leg, create_quarterly_leg
from src.libor_swaps import (
    LiborCurve,
    LiborSwap,
    calculate_par_swap_rate_libor,
    calculate_par_swap_rate_libor_simplified,
)


@pytest.mark.parametrize("maturity", [2, 5, 10, 30])
def test_par_swap_has_zero_pv(maturity):
    """A swap struck at the par rate has zero present value (eq. 3-4)."""
    curve = LiborCurve(rate=0.04)
    fixed = create_annual_leg(0, maturity)
    floating = create_quarterly_leg(0, maturity)

    par_rate = calculate_par_swap_rate_libor(fixed, floating, curve)
    swap = LiborSwap(fixed, floating, par_rate, curve)

    assert abs(swap.pv_payer_swap()) < 1e-10


def test_simplified_matches_general_when_funding_at_libor():
    """Eq. (7) and eq. (6) agree when the funding curve is the LIBOR curve."""
    curve = LiborCurve(rate=0.045)
    fixed = create_annual_leg(0, 7)
    floating = create_quarterly_leg(0, 7)

    simplified = calculate_par_swap_rate_libor_simplified(fixed, floating, curve)
    general = calculate_par_swap_rate_libor(fixed, floating, curve, funding_curve=curve)

    assert simplified == pytest.approx(general, abs=1e-12)


def test_ois_funding_changes_par_rate():
    """Switching the discount curve from LIBOR to a lower OIS curve moves the
    par fixed rate. With these (flat) inputs the OIS-funded par rate is lower,
    matching the multi-curve example in ``examples/test_swaps.py``."""
    libor = LiborCurve(rate=0.04)
    ois = DiscountCurve(rate=0.035)
    fixed = create_annual_leg(0, 5)
    floating = create_quarterly_leg(0, 5)

    par_libor = calculate_par_swap_rate_libor(fixed, floating, libor, funding_curve=libor)
    par_ois = calculate_par_swap_rate_libor(fixed, floating, libor, funding_curve=ois)

    assert par_ois < par_libor
    assert par_ois != pytest.approx(par_libor, abs=1e-9)


def test_payer_receiver_are_opposite():
    curve = LiborCurve(rate=0.04)
    fixed = create_annual_leg(0, 5)
    floating = create_quarterly_leg(0, 5)
    swap = LiborSwap(fixed, floating, 0.05, curve)

    assert swap.pv_payer_swap() == pytest.approx(-swap.pv_receiver_swap(), abs=1e-15)
