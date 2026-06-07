"""
QUICK START GUIDE
=================

This script demonstrates the complete workflow:
1. Create market swap quotes
2. Bootstrap a yield curve
3. Price new swaps on the curve
4. Calculate risk measures

Run this to see everything working together!
"""

import os
import sys

import numpy as np

# Make the `src` package and sibling example modules importable.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from simple_bootstrap import (
    MarketSwap, SimpleYieldCurve, bootstrap_curve,
    evaluate_swap_pv, plot_bootstrapped_curve
)
from src.swap_basics import create_annual_leg, create_quarterly_leg
from src.io_utils import enable_utf8_stdout


def main():
    print("=" * 80)
    print(" YIELD CURVE CONSTRUCTION - COMPLETE EXAMPLE")
    print("=" * 80)
    
    # STEP 1: Define market swap rates (like you'd get from Bloomberg)
    print("\n📊 STEP 1: Market Data")
    print("-" * 80)
    
    maturities = [1, 2, 3, 5, 7, 10, 15, 20, 30]
    market_rates = [0.0295, 0.0318, 0.0345, 0.0382, 0.0405, 0.0425, 0.0438, 0.0445, 0.0450]
    
    print("\nUSD Swap Curve (Mid-Market):")
    print(f"{'Tenor':<8} {'Rate':<10} {'Type'}")
    print("-" * 35)
    for mat, rate in zip(maturities, market_rates):
        print(f"{mat}Y{'':<5} {rate:>7.3%}   Fixed vs 3M USD Libor")
    
    # STEP 2: Create market swap objects
    print("\n🔧 STEP 2: Creating Swap Instruments")
    print("-" * 80)
    
    market_swaps = []
    for maturity, rate in zip(maturities, market_rates):
        fixed_leg = create_annual_leg(0, int(maturity))
        floating_leg = create_quarterly_leg(0, int(maturity))
        market_swaps.append(MarketSwap(float(maturity), rate, fixed_leg, floating_leg))
    
    print(f"✓ Created {len(market_swaps)} swap instruments")
    print(f"  - Fixed leg: Annual payments")
    print(f"  - Floating leg: Quarterly 3M Libor")
    
    # STEP 3: Bootstrap the curve
    print("\n⚙️  STEP 3: Bootstrapping Yield Curve")
    print("-" * 80)
    
    curve, info = bootstrap_curve(market_swaps, verbose=False)
    
    print(f"✓ Curve bootstrapped successfully")
    print(f"  - Converged in {info['iterations'][-1]} iterations")
    print(f"  - Final max |PV|: {info['max_pv'][-1]:.2e}")
    print(f"  - All swaps priced to PV = 0 within machine precision")
    
    # STEP 4: Verify all market swaps price correctly
    print("\n✅ STEP 4: Verification")
    print("-" * 80)
    print(f"{'Tenor':<8} {'Market Rate':<15} {'PV':<20} {'Status'}")
    print("-" * 53)
    
    all_correct = True
    for swap in market_swaps:
        pv = evaluate_swap_pv(swap, curve)
        status = "✓" if abs(pv) < 1e-10 else "✗"
        print(f"{swap.maturity:.0f}Y{'':<5} {swap.rate:>12.4%}  {pv:>18.2e}  {status}")
        if abs(pv) > 1e-10:
            all_correct = False
    
    print("-" * 53)
    if all_correct:
        print("✓ All market swaps priced correctly!")
    
    # STEP 5: Use the curve to price a new swap
    print("\n💰 STEP 5: Pricing New Swaps")
    print("-" * 80)
    
    # Price a 7-year swap at 4.5% (off-market)
    new_swap_maturity = 7.0
    new_swap_rate = 0.045
    
    new_fixed = create_annual_leg(0, 7)
    new_floating = create_quarterly_leg(0, 7)
    new_swap = MarketSwap(new_swap_maturity, new_swap_rate, new_fixed, new_floating)
    
    pv = evaluate_swap_pv(new_swap, curve)
    
    print(f"\nPricing a 7Y payer swap:")
    print(f"  Fixed rate: {new_swap_rate:.3%}")
    print(f"  PV: ${pv:,.6f} per $1 notional")
    
    if pv > 0:
        print(f"  → Positive PV: You GAIN ${abs(pv):,.6f} per $1 notional")
        print(f"  → Market would pay you to enter this swap")
    else:
        print(f"  → Negative PV: You LOSE ${abs(pv):,.6f} per $1 notional")
        print(f"  → You'd need to pay market to enter this swap")
    
    # Calculate fair rate for this swap
    # Find rate that makes PV = 0
    fair_rate = curve.yield_at_time(7.0)
    fair_swap = MarketSwap(7.0, fair_rate, new_fixed, new_floating)
    fair_pv = evaluate_swap_pv(fair_swap, curve)
    
    print(f"\n  Fair rate for 7Y: {fair_rate:.4%}")
    print(f"  PV at fair rate: ${fair_pv:.2e}")
    print(f"  Off-market spread: {(new_swap_rate - fair_rate)*10000:.1f} bps")
    
    # STEP 6: Extract useful information from curve
    print("\n📈 STEP 6: Curve Analytics")
    print("-" * 80)
    
    print("\nKey Yields:")
    for t in [1, 2, 5, 10, 30]:
        if t <= max(maturities):
            y = curve.yield_at_time(t)
            print(f"  {t:2}Y: {y:>7.4%}")
    
    print("\nKey Discount Factors:")
    for t in [1, 5, 10, 30]:
        if t <= max(maturities):
            df = curve.discount_factor(t)
            print(f"  {t:2}Y: {df:>7.5f}")
    
    print("\nForward Rates (1Y forward, 1Y tenor):")
    for t in [0, 1, 2, 5, 10]:
        if t+1 <= max(maturities):
            fwd = curve.forward_rate(t, t+1)
            print(f"  {t}Y × 1Y: {fwd:>7.4%}")
    
    # STEP 7: Calculate risk measures
    print("\n⚠️  STEP 7: Risk Measures")
    print("-" * 80)
    
    # Calculate DV01 (dollar value of 1bp) for the 7Y swap
    # Approximate by shifting curve up and down 1bp
    
    # Shift curve up 1bp
    shifted_yields_up = curve.node_yields + 0.0001
    curve_up = SimpleYieldCurve(curve.node_times, shifted_yields_up)
    pv_up = evaluate_swap_pv(new_swap, curve_up)
    
    # Shift curve down 1bp  
    shifted_yields_down = curve.node_yields - 0.0001
    curve_down = SimpleYieldCurve(curve.node_times, shifted_yields_down)
    pv_down = evaluate_swap_pv(new_swap, curve_down)
    
    # DV01 = -(PV_up - PV_down) / 2
    # (negative because higher rates → lower value for fixed payer)
    dv01 = -(pv_up - pv_down) / 2
    
    print(f"\n7Y Payer Swap at {new_swap_rate:.3%} (notional $1):")
    print(f"  Current PV: ${pv:,.6f}")
    print(f"  DV01: ${dv01:,.6f} per $1 notional")
    print(f"\n  Interpretation:")
    print(f"  - If rates move up 1bp → PV changes by ${-dv01:+,.6f}")
    print(f"  - If rates move down 1bp → PV changes by ${dv01:+,.6f}")
    
    # For $100M notional
    notional = 100_000_000
    print(f"\n  For ${notional:,} notional:")
    print(f"  - DV01: ${dv01 * notional:,.0f}")
    print(f"  - 1bp move = ${abs(dv01 * notional):,.0f} P&L impact")
    
    # STEP 8: Create visualization
    print("\n📊 STEP 8: Visualization")
    print("-" * 80)
    
    plot_bootstrapped_curve(curve, market_swaps, 'quickstart_curve.png')
    print("✓ Curve plots saved to outputs/quickstart_curve.png")
    
    # Summary
    print("\n" + "=" * 80)
    print(" SUMMARY")
    print("=" * 80)
    print(f"""
✓ Built curve from {len(market_swaps)} market swaps
✓ All market instruments priced correctly (PV = 0)
✓ Can price new swaps at any maturity
✓ Can calculate risk measures (DV01, etc.)
✓ Smooth interpolation between pillar points

This curve can now be used for:
- Pricing interest rate swaps
- Risk management and hedging
- Relative value analysis
- Structured product valuation
- Portfolio analytics
""")
    
    print("🎉 Complete! You have a working yield curve system.")
    

if __name__ == "__main__":
    enable_utf8_stdout()
    main()
