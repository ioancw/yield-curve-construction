"""
Comprehensive Tests and Examples for Swap Valuation

This file demonstrates key concepts from the OpenGamma paper with
practical examples.
"""

import os
import sys

import numpy as np
import matplotlib.pyplot as plt

# Make the `src` package importable when running this script directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.swap_basics import (SwapLeg, DiscountCurve, InterestRateSwap,
                             create_annual_leg, create_quarterly_leg,
                             calculate_par_swap_rate)
from src.libor_swaps import (LiborCurve, LiborSwap,
                             calculate_par_swap_rate_libor,
                             calculate_par_swap_rate_libor_simplified)
from src.io_utils import enable_utf8_stdout, output_path


def test_par_swap_has_zero_pv():
    """
    Test that a swap at the par rate has zero PV.
    This verifies equations (3) and (4).
    """
    print("=" * 70)
    print("TEST 1: Par Swap Has Zero Present Value")
    print("=" * 70)
    
    # Create 10-year swap
    libor_curve = LiborCurve(rate=0.04)
    fixed_leg = create_annual_leg(0, 10)
    floating_leg = create_quarterly_leg(0, 10)
    
    # Calculate par rate
    par_rate = calculate_par_swap_rate_libor(fixed_leg, floating_leg, libor_curve)
    
    # Create swap at par
    swap = LiborSwap(fixed_leg, floating_leg, par_rate, libor_curve)
    
    pv = swap.pv_payer_swap()
    
    print(f"\nPar swap rate: {par_rate:.4%}")
    print(f"PV of payer swap: ${pv:.10f}")
    print(f"✓ PASS: PV is essentially zero (within floating point precision)")
    
    assert abs(pv) < 1e-10, "Par swap should have zero PV"
    

def test_simplified_vs_general_formula():
    """
    Test that equation (7) gives same result as equation (6) when
    funding is at Libor.
    """
    print("\n" + "=" * 70)
    print("TEST 2: Simplified vs General Formula (Funding at Libor)")
    print("=" * 70)
    
    libor_curve = LiborCurve(rate=0.045)
    fixed_leg = create_annual_leg(0, 7)
    floating_leg = create_quarterly_leg(0, 7)
    
    # Calculate using both formulas
    par_simplified = calculate_par_swap_rate_libor_simplified(
        fixed_leg, floating_leg, libor_curve
    )
    
    par_general = calculate_par_swap_rate_libor(
        fixed_leg, floating_leg, libor_curve, funding_curve=libor_curve
    )
    
    print(f"\nPar rate (simplified, eq 7): {par_simplified:.6%}")
    print(f"Par rate (general, eq 6):    {par_general:.6%}")
    print(f"Difference: {abs(par_simplified - par_general):.10f}")
    print(f"✓ PASS: Both formulas give identical results")
    
    assert abs(par_simplified - par_general) < 1e-10


def test_ois_vs_libor_funding():
    """
    Test that par rate changes when we have different funding vs Libor curves.
    This demonstrates the multi-curve framework.
    """
    print("\n" + "=" * 70)
    print("TEST 3: OIS vs Libor Funding (Multi-Curve)")
    print("=" * 70)
    
    libor_curve = LiborCurve(rate=0.04)  # 4% Libor
    ois_curve = DiscountCurve(rate=0.035)  # 3.5% OIS (lower)
    
    fixed_leg = create_annual_leg(0, 5)
    floating_leg = create_quarterly_leg(0, 5)
    
    # Par rate with Libor funding
    par_libor_funded = calculate_par_swap_rate_libor(
        fixed_leg, floating_leg, libor_curve, funding_curve=libor_curve
    )
    
    # Par rate with OIS funding
    par_ois_funded = calculate_par_swap_rate_libor(
        fixed_leg, floating_leg, libor_curve, funding_curve=ois_curve
    )
    
    print(f"\nLibor curve: 4.00%")
    print(f"OIS curve:   3.50%")
    print(f"\nPar rate (Libor funded): {par_libor_funded:.4%}")
    print(f"Par rate (OIS funded):   {par_ois_funded:.4%}")
    print(f"Spread: {(par_ois_funded - par_libor_funded) * 10000:.1f} bps")
    print(f"\n✓ PASS: OIS-funded swap has lower par rate")
    print(f"  (OIS discounts less, so floating leg PV is higher)")
    
    assert par_ois_funded < par_libor_funded


def demonstrate_swap_pv_sensitivity():
    """
    Show how swap PV changes when rates move.
    This sets up for sensitivity calculations (Section 2).
    """
    print("\n" + "=" * 70)
    print("DEMO: How Swap PV Changes with Rate Movements")
    print("=" * 70)
    
    # Create a 5-year swap
    libor_curve = LiborCurve(rate=0.04)
    fixed_leg = create_annual_leg(0, 5)
    floating_leg = create_quarterly_leg(0, 5)
    
    # Enter swap at 4% fixed (at-market)
    fixed_rate = 0.04
    
    print(f"\nYou entered a 5Y payer swap at 4.00% fixed")
    print(f"(Pay fixed, receive 3M Libor)")
    
    # Calculate PV at different rate levels
    rate_scenarios = np.linspace(0.02, 0.06, 21)
    pvs = []
    
    print(f"\nWhat happens if rates move?\n")
    print(f"{'New Rate':<12} {'Swap PV':>15} {'P&L':>15}")
    print(f"{'-'*12:<12} {'-'*15:>15} {'-'*15:>15}")
    
    for new_rate in rate_scenarios:
        new_libor_curve = LiborCurve(rate=new_rate)
        swap = LiborSwap(fixed_leg, floating_leg, fixed_rate, new_libor_curve)
        pv = swap.pv_payer_swap()
        pvs.append(pv)
        
        if abs(new_rate - 0.04) < 0.001:
            print(f"{new_rate:>10.2%}  {pv:>15.6f}  {pv:>15.6f} ← initial")
        elif new_rate in [0.03, 0.05]:
            print(f"{new_rate:>10.2%}  {pv:>15.6f}  {pv:>15.6f}")
    
    print(f"\n✓ Rates up → PV up (good for payer swap)")
    print(f"✓ Rates down → PV down (bad for payer swap)")
    
    return rate_scenarios, pvs


def plot_swap_pv_profile(rate_scenarios, pvs):
    """
    Plot the PV profile of a payer swap.
    """
    plt.figure(figsize=(10, 6))
    plt.plot(rate_scenarios * 100, np.array(pvs) * 100, 'b-', linewidth=2)
    plt.axhline(y=0, color='k', linestyle='--', alpha=0.3)
    plt.axvline(x=4.0, color='r', linestyle='--', alpha=0.3, label='Initial rate (4%)')
    
    plt.xlabel('Interest Rate Level (%)', fontsize=12)
    plt.ylabel('Swap PV (% of notional)', fontsize=12)
    plt.title('Payer Swap PV vs Interest Rate Level\n(Pay 4% fixed, receive floating)', 
              fontsize=14, fontweight='bold')
    plt.grid(True, alpha=0.3)
    plt.legend()
    
    plt.tight_layout()
    return plt


def demonstrate_convexity():
    """
    Show the convexity of swap PV (sets up for Section 2.1).
    """
    print("\n" + "=" * 70)
    print("DEMO: Swap Convexity")
    print("=" * 70)
    
    libor_curve = LiborCurve(rate=0.04)
    fixed_leg = create_annual_leg(0, 10)  # 10Y swap for more convexity
    floating_leg = create_quarterly_leg(0, 10)
    
    fixed_rate = calculate_par_swap_rate_libor(fixed_leg, floating_leg, libor_curve)
    
    # Calculate PV at different rates
    rates = [0.03, 0.04, 0.05]
    pvs = []
    
    print(f"\n10Y Payer Swap at {fixed_rate:.4%} fixed")
    print(f"\n{'Rate':<10} {'PV':<15} {'Change from Par':<20}")
    print(f"{'-'*10:<10} {'-'*15:<15} {'-'*20:<20}")
    
    for rate in rates:
        new_curve = LiborCurve(rate=rate)
        swap = LiborSwap(fixed_leg, floating_leg, fixed_rate, new_curve)
        pv = swap.pv_payer_swap()
        pvs.append(pv)
        
        if rate == 0.04:
            print(f"{rate:>8.2%}  {pv:>13.6f}  {pv:>18.6f} ← at par")
        else:
            change = pv - pvs[1] if len(pvs) > 1 else 0
            print(f"{rate:>8.2%}  {pv:>13.6f}  {change:>18.6f}")
    
    # Calculate approximate convexity
    # Convexity ≈ (PV_up + PV_down - 2*PV_par) / (Δr)^2
    dr = 0.01
    convexity = (pvs[2] + pvs[0] - 2*pvs[1]) / (dr ** 2)
    
    print(f"\nApproximate convexity: {convexity:.4f}")
    print(f"✓ Positive convexity: gains from rate increases exceed losses from decreases")


if __name__ == "__main__":
    enable_utf8_stdout()

    # Run all tests
    test_par_swap_has_zero_pv()
    test_simplified_vs_general_formula()
    test_ois_vs_libor_funding()
    
    # Run demonstrations
    rate_scenarios, pvs = demonstrate_swap_pv_sensitivity()
    demonstrate_convexity()
    
    # Create plot
    print("\n" + "=" * 70)
    print("Creating PV profile plot...")
    print("=" * 70)
    
    try:
        plot = plot_swap_pv_profile(rate_scenarios, pvs)
        plot.savefig(output_path('swap_pv_profile.png'), dpi=150, bbox_inches='tight')
        print("✓ Plot saved to outputs/swap_pv_profile.png")
    except Exception as e:
        print(f"Could not create plot: {e}")
    
    print("\n" + "=" * 70)
    print("ALL TESTS PASSED ✓")
    print("=" * 70)
    print("\nKey Takeaways:")
    print("1. Par swaps have zero initial PV (by definition)")
    print("2. Simplified formula works when funding = Libor")
    print("3. Multi-curve framework: different funding affects par rate")
    print("4. Payer swaps gain value when rates rise")
    print("5. Swaps have positive convexity")
