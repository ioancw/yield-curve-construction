"""
Yield Curve Construction Framework
===================================

A complete implementation of modern yield curve construction for fixed income markets.

Core Modules:
- swap_basics: Foundation classes for swaps and discount curves
- libor_swaps: LIBOR framework and multi-curve valuation
- swap_sensitivities: Analytical sensitivities for risk management
- interpolation_methods: Linear and cubic spline interpolation
- sofr_curves: SOFR/RFR curves with compounding mechanics
- piecewise_interpolation: Segmented curves with different methods per segment

Example Usage:
    >>> from src import LiborCurve, LiborSwap
    >>> from src.swap_basics import create_annual_leg, create_quarterly_leg
    >>> from src.libor_swaps import calculate_par_swap_rate_libor
    >>> curve = LiborCurve(rate=0.04)
    >>> fixed, floating = create_annual_leg(0, 5), create_quarterly_leg(0, 5)
    >>> par_rate = calculate_par_swap_rate_libor(fixed, floating, curve)
    >>> swap = LiborSwap(fixed, floating, par_rate, curve)
    >>> pv = swap.pv_payer_swap()  # ~0 at par

A runnable bootstrapping walkthrough lives in ``examples/quickstart.py``.

Based on:
    "The Analytic Framework for Implying Yield Curves from Market Data"
    Richard White, OpenGamma, March 2012
"""

__version__ = "1.0.0"
__author__ = "Yield Curve Construction Project"

# Core classes
from .swap_basics import SwapLeg, DiscountCurve, InterestRateSwap
from .libor_swaps import LiborCurve, LiborSwap
from .interpolation_methods import InterpolatedYieldCurve
from .sofr_curves import SOFRCurve, SOFRFuture, SOFRSwap, SOFRCurveBootstrapper
from .piecewise_interpolation import PiecewiseYieldCurve, CurveSegment

__all__ = [
    # Basic components
    'SwapLeg',
    'DiscountCurve',
    'InterestRateSwap',
    
    # LIBOR framework
    'LiborCurve',
    'LiborSwap',
    
    # Interpolation
    'InterpolatedYieldCurve',
    
    # SOFR/RFR
    'SOFRCurve',
    'SOFRFuture',
    'SOFRSwap',
    'SOFRCurveBootstrapper',
    
    # Piecewise
    'PiecewiseYieldCurve',
    'CurveSegment',
]
