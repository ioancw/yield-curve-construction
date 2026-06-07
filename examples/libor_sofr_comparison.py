"""
LIBOR to SOFR Transition - Complete Guide
==========================================

This module demonstrates the key differences between LIBOR and SOFR curves,
and provides practical examples of the transition.
"""

import os
import sys

import numpy as np
import matplotlib.pyplot as plt
from typing import Tuple

# Make the `src` package importable when running this script directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sofr_curves import (
    SOFRCurve, SOFRFuture, SOFRSwap,
    SOFRCurveBootstrapper, value_sofr_swap
)
from src.libor_swaps import LiborCurve, LiborSwap
from src.swap_basics import create_annual_leg, create_quarterly_leg
from src.interpolation_methods import InterpolatedYieldCurve
from src.io_utils import enable_utf8_stdout, output_path


def create_comparison_curves() -> Tuple[LiborCurve, SOFRCurve]:
    """
    Create comparable LIBOR and SOFR curves for visualization.
    
    Historical context:
    - Pre-2008: Single LIBOR curve
    - 2008-2023: LIBOR (projection) + OIS (discounting)
    - Post-2023: SOFR only
    
    Returns:
        Tuple of (LiborCurve, SOFRCurve)
    """
    # Create simple curves with similar shape
    times = np.array([0.25, 0.5, 1, 2, 3, 5, 7, 10, 15, 20, 30])
    
    # LIBOR yields (higher due to credit risk)
    libor_yields = np.array([
        0.0520,  # 3M
        0.0515,  # 6M
        0.0505,  # 1Y
        0.0490,  # 2Y
        0.0480,  # 3Y
        0.0470,  # 5Y
        0.0460,  # 7Y
        0.0450,  # 10Y
        0.0440,  # 15Y
        0.0435,  # 20Y
        0.0430,  # 30Y
    ])
    
    # SOFR yields (lower - secured, no credit spread)
    sofr_yields = np.array([
        0.0500,  # 3M
        0.0495,  # 6M
        0.0485,  # 1Y
        0.0470,  # 2Y
        0.0460,  # 3Y
        0.0450,  # 5Y
        0.0440,  # 7Y
        0.0430,  # 10Y
        0.0420,  # 15Y
        0.0415,  # 20Y
        0.0410,  # 30Y
    ])
    
    libor_curve_interp = InterpolatedYieldCurve(times, libor_yields, method='cubic')
    sofr_curve_interp = InterpolatedYieldCurve(times, sofr_yields, method='cubic')
    
    libor_curve = LiborCurve(rate=0.05)  # Simple flat for demo
    libor_curve.interpolator = libor_curve_interp
    
    sofr_curve = SOFRCurve(sofr_curve_interp)
    
    return libor_curve, sofr_curve


def compare_libor_sofr_visually():
    """
    Create comprehensive visual comparison of LIBOR vs SOFR.
    """
    libor_curve, sofr_curve = create_comparison_curves()
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    t_plot = np.linspace(0.1, 30, 300)
    
    # Plot 1: Yield curves
    ax = axes[0, 0]
    
    libor_yields = [libor_curve.interpolator.yield_at_time(t) for t in t_plot]
    sofr_yields = [sofr_curve.curve.yield_at_time(t) for t in t_plot]
    spread = np.array(libor_yields) - np.array(sofr_yields)
    
    ax.plot(t_plot, np.array(libor_yields) * 100, 'b-', linewidth=2, label='3M LIBOR')
    ax.plot(t_plot, np.array(sofr_yields) * 100, 'r-', linewidth=2, label='SOFR')
    ax.fill_between(t_plot, np.array(libor_yields) * 100, np.array(sofr_yields) * 100,
                     alpha=0.3, color='orange', label='Credit Spread')
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Yield (%)', fontsize=11)
    ax.set_title('LIBOR vs SOFR Yield Curves', fontsize=12, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 2: Spread
    ax = axes[0, 1]
    ax.plot(t_plot, spread * 10000, 'g-', linewidth=2)
    ax.axhline(0, color='k', linestyle='--', alpha=0.3)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('LIBOR - SOFR (bps)', fontsize=11)
    ax.set_title('Credit/Liquidity Spread (LIBOR - SOFR)', fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3)
    
    # Plot 3: Discount factors
    ax = axes[1, 0]
    
    libor_df = [libor_curve.interpolator.discount_factor(t) for t in t_plot]
    sofr_df = [sofr_curve.discount_factor(t) for t in t_plot]
    
    ax.plot(t_plot, libor_df, 'b-', linewidth=2, label='LIBOR')
    ax.plot(t_plot, sofr_df, 'r-', linewidth=2, label='SOFR')
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Discount Factor p(t)', fontsize=11)
    ax.set_title('Discount Curves', fontsize=12, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 4: Forward rates (3M)
    ax = axes[1, 1]
    
    libor_fwd = []
    sofr_fwd = []
    for t in t_plot[:-1]:
        if t + 0.25 <= 30:
            libor_fwd.append(libor_curve.interpolator.forward_rate(t, t + 0.25) * 100)
            sofr_fwd.append(sofr_curve.compounded_rate(t, t + 0.25) * 100)
    
    ax.plot(t_plot[:-1][:len(libor_fwd)], libor_fwd, 'b-', linewidth=2, label='3M LIBOR Forward')
    ax.plot(t_plot[:-1][:len(sofr_fwd)], sofr_fwd, 'r-', linewidth=2, label='3M Compounded SOFR')
    
    ax.set_xlabel('Start of Forward Period (years)', fontsize=11)
    ax.set_ylabel('Forward Rate (%)', fontsize=11)
    ax.set_title('3-Month Forward Rates', fontsize=12, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_path('libor_sofr_comparison.png'), dpi=150, bbox_inches='tight')

    return fig


def demonstrate_compounding_difference():
    """
    Show the key difference: term rate (LIBOR) vs compounded overnight (SOFR).
    """
    print("=" * 80)
    print("KEY DIFFERENCE: Term Rate vs Compounded Overnight")
    print("=" * 80)
    
    print("\nLIBOR (3-Month Term Rate):")
    print("  - Set at beginning of period")
    print("  - Simple interest: Payment = Notional × Rate × α")
    print("  - No compounding")
    print("  - Example: 5.00% for 3 months")
    print("    → Payment = $1M × 5.00% × 0.25 = $12,500")
    
    print("\nSOFR (Compounded Overnight):")
    print("  - Compounds daily throughout period")
    print("  - Known only at end of period ('in arrears')")
    print("  - Formula: (1 + r_total)^α = ∏(1 + r_i × δ_i)")
    print("  - Example: If average daily SOFR = 5.00%")
    print("    → Compounded rate ≈ 5.00% (for short periods)")
    print("    → Payment = $1M × 5.00% × 0.25 ≈ $12,500")
    
    print("\n" + "-" * 80)
    print("For short periods (3M), difference is small (~0.01%)")
    print("For longer periods, compounding effect is more significant")
    print("-" * 80)
    
    # Numerical example
    print("\nNumerical Example - 1 Year Period:")
    print()
    
    # LIBOR: Simple
    libor_rate = 0.05
    simple_payment = 1_000_000 * libor_rate * 1.0
    
    print(f"LIBOR (simple interest):")
    print(f"  Rate: {libor_rate:.2%}")
    print(f"  Payment: ${simple_payment:,.2f}")
    
    # SOFR: Compound
    sofr_daily_rate = 0.05
    days = 360  # ACT/360
    compound_factor = (1 + sofr_daily_rate / 360) ** days
    sofr_effective = compound_factor - 1
    compound_payment = 1_000_000 * sofr_effective
    
    print(f"\nSOFR (compounded daily):")
    print(f"  Daily rate: {sofr_daily_rate:.2%}")
    print(f"  Effective annual: {sofr_effective:.4%}")
    print(f"  Payment: ${compound_payment:,.2f}")
    
    print(f"\nDifference: ${compound_payment - simple_payment:,.2f}")
    print(f"            ({(compound_payment/simple_payment - 1) * 100:.3f}%)")


def create_transition_timeline():
    """Show the historical timeline of the LIBOR to SOFR transition."""
    
    print("\n" + "=" * 80)
    print("LIBOR → SOFR TRANSITION TIMELINE")
    print("=" * 80)
    
    timeline = [
        ("Pre-2008", "LIBOR Era", 
         "Single LIBOR curve for projection and discounting"),
        
        ("2008", "Financial Crisis", 
         "LIBOR-OIS spread blows out, exposing credit risk"),
        
        ("2009-2017", "Multi-Curve Framework", 
         "Separate curves: LIBOR (projection) + OIS (discounting)"),
        
        ("2017", "SOFR Created", 
         "Fed creates SOFR as LIBOR replacement (based on repo market)"),
        
        ("2021", "LIBOR Phase-Out Announced", 
         "Most USD LIBOR tenors to cease December 31, 2021"),
        
        ("June 2023", "LIBOR Ends", 
         "All USD LIBOR tenors discontinued"),
        
        ("2023+", "SOFR Era", 
         "SOFR is the risk-free rate for USD markets"),
    ]
    
    for date, event, description in timeline:
        print(f"\n{date:>12}: {event}")
        print(f"             {description}")
    
    print("\n" + "=" * 80)


def compare_market_conventions():
    """
    Compare market conventions between LIBOR and SOFR swaps.
    """
    print("\n" + "=" * 80)
    print("MARKET CONVENTIONS COMPARISON")
    print("=" * 80)
    
    conventions = [
        ("Aspect", "LIBOR Swap", "SOFR Swap"),
        ("-" * 20, "-" * 30, "-" * 30),
        ("Reference Rate", "3M USD LIBOR", "Daily SOFR"),
        ("Rate Type", "Term rate (3 months)", "Overnight rate"),
        ("Fixing", "At start of period", "Daily throughout period"),
        ("Payment Timing", "In advance (known at start)", "In arrears (known at end)"),
        ("Calculation", "Simple interest", "Daily compounding"),
        ("Day Count", "ACT/360", "ACT/360"),
        ("Fixed Frequency", "Semi-annual or annual", "Annual or semi-annual"),
        ("Float Frequency", "Quarterly (3M)", "Varies (often quarterly)"),
        ("Curves Needed", "2 (LIBOR + OIS)", "1 (SOFR only)"),
        ("Credit Spread", "Yes (~10-50 bps)", "No (secured rate)"),
        ("Liquidity", "Excellent (was)", "Excellent (now)"),
        ("Manipulation Risk", "Yes (scandal 2012)", "Minimal (based on trades)"),
    ]
    
    # Print table
    print(f"\n{conventions[0][0]:<25} {conventions[0][1]:<35} {conventions[0][2]:<35}")
    print(f"{conventions[1][0]:<25} {conventions[1][1]:<35} {conventions[1][2]:<35}")
    
    for row in conventions[2:]:
        print(f"{row[0]:<25} {row[1]:<35} {row[2]:<35}")


if __name__ == "__main__":
    enable_utf8_stdout()

    print("=" * 80)
    print(" COMPREHENSIVE LIBOR vs SOFR COMPARISON")
    print("=" * 80)
    
    # Timeline
    create_transition_timeline()
    
    # Conventions
    compare_market_conventions()
    
    # Compounding
    demonstrate_compounding_difference()
    
    # Visual comparison
    print("\n" + "=" * 80)
    print("Creating visual comparison...")
    print("=" * 80)
    
    compare_libor_sofr_visually()
    print("✓ Plot saved to outputs/libor_sofr_comparison.png")
    
    # Summary
    print("\n" + "=" * 80)
    print(" KEY TAKEAWAYS")
    print("=" * 80)
    
    print("""
1. SOFR is SECURED (repo market) → Lower rate than LIBOR
   - Typical spread: LIBOR = SOFR + 10-50 bps

2. SOFR is OVERNIGHT → Requires daily compounding
   - LIBOR: Simple term rate
   - SOFR: Compound of daily rates

3. SOFR is KNOWN IN ARREARS → Different hedging
   - LIBOR: Known at start, hedge forward exposure
   - SOFR: Known at end, less forward risk

4. SOFR uses SINGLE CURVE → Simpler bootstrapping
   - LIBOR: Need projection + funding curves
   - SOFR: One curve does both

5. SOFR FUTURES exist → Can build curve from 0-30Y
   - CME lists 1M and 3M SOFR futures
   - Plus SOFR swaps out to 30Y

6. NO CONVEXITY ADJUSTMENT on SOFR futures
   - LIBOR futures: Needed correction
   - SOFR futures: Cash-settled to actual compounded rate
   
7. BASIS SWAPS facilitate transition
   - LIBOR vs SOFR swaps
   - Allow conversion of legacy LIBOR exposure
    """)
    
    print("=" * 80)
    print(" PRACTICAL IMPLICATIONS FOR YOUR WORK")
    print("=" * 80)
    
    print("""
✓ Your existing PCA framework still applies to SOFR curves
✓ SOFR curves are actually SIMPLER (single curve vs multi-curve)
✓ Forward rate calculation is now just compounding (no basis issues)
✓ Anomaly detection: Watch for deviations in SOFR futures strip
✓ Relative value: Compare SOFR swap spread to futures strip
    
For gilt markets:
✓ SONIA (Sterling Overnight Index Average) is UK equivalent
✓ Same principles apply (overnight, compounded, in arrears)
✓ Your curve construction framework works for SONIA too
    """)
    
    print("=" * 80)
    print("✓ COMPLETE GUIDE FINISHED")
    print("=" * 80)
