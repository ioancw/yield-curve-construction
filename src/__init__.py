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
    >>> from src.simple_bootstrap import bootstrap_curve, MarketSwap
    >>> swaps = [MarketSwap(1, 0.03), MarketSwap(5, 0.035)]
    >>> curve, info = bootstrap_curve(swaps)
    >>> yield_3y = curve.yield_at_time(3.0)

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
