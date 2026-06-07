"""
Curve Bootstrapping with Cubic Spline Interpolation
====================================================

This is an enhanced version of simple_bootstrap.py that uses cubic spline
interpolation instead of linear. The Newton-Raphson algorithm is identical,
but the interpolation provides smoother forward rates.

Key difference:
- Linear: Forward rates have kinks at nodes
- Cubic spline: Forward rates are smooth (C2 continuous)
"""

import os
import sys

import numpy as np
from typing import List, Tuple
import matplotlib.pyplot as plt
from dataclasses import dataclass

# Make the `src` package importable when running this script directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.swap_basics import SwapLeg, create_annual_leg, create_quarterly_leg
from src.interpolation_methods import InterpolatedYieldCurve
from src.io_utils import enable_utf8_stdout, output_path


@dataclass
class MarketSwap:
    """Market swap quote."""
    maturity: float
    rate: float
    fixed_leg: SwapLeg
    floating_leg: SwapLeg


def evaluate_swap_pv(market_swap: MarketSwap, 
                     curve: InterpolatedYieldCurve) -> float:
    """Calculate PV of a swap given a yield curve."""
    # Forward rates
    forward_rates = curve.forward_rates_for_schedule(
        market_swap.floating_leg.payment_times
    )
    
    # PV of floating leg
    float_df = curve.discount_factors(market_swap.floating_leg.payment_times)
    pv_float = np.sum(
        forward_rates * 
        market_swap.floating_leg.accrual_fractions * 
        float_df
    )
    
    # PV of fixed leg
    fixed_df = curve.discount_factors(market_swap.fixed_leg.payment_times)
    pv_fixed = np.sum(
        market_swap.rate * 
        market_swap.fixed_leg.accrual_fractions * 
        fixed_df
    )
    
    return pv_float - pv_fixed


def evaluate_all_swap_pvs(market_swaps: List[MarketSwap], 
                          curve: InterpolatedYieldCurve) -> np.ndarray:
    """Evaluate PV of all swaps."""
    pvs = np.zeros(len(market_swaps))
    for i, swap in enumerate(market_swaps):
        pvs[i] = evaluate_swap_pv(swap, curve)
    return pvs


def calculate_jacobian_finite_diff(market_swaps: List[MarketSwap],
                                   node_times: np.ndarray,
                                   yields: np.ndarray,
                                   method: str = 'cubic',
                                   epsilon: float = 1e-6) -> np.ndarray:
    """
    Calculate Jacobian using finite differences.
    
    Works with any interpolation method.
    """
    n = len(market_swaps)
    jacobian = np.zeros((n, n))
    
    # Baseline PVs
    base_curve = InterpolatedYieldCurve(node_times, yields, method=method)
    base_pvs = evaluate_all_swap_pvs(market_swaps, base_curve)
    
    # Perturb each yield
    for j in range(n):
        yields_perturbed = yields.copy()
        yields_perturbed[j] += epsilon
        
        perturbed_curve = InterpolatedYieldCurve(node_times, yields_perturbed, method=method)
        perturbed_pvs = evaluate_all_swap_pvs(market_swaps, perturbed_curve)
        
        jacobian[:, j] = (perturbed_pvs - base_pvs) / epsilon
    
    return jacobian


def bootstrap_curve_spline(market_swaps: List[MarketSwap],
                           method: str = 'cubic',
                           max_iterations: int = 50,
                           tolerance: float = 1e-12,
                           verbose: bool = True) -> Tuple[InterpolatedYieldCurve, dict]:
    """
    Bootstrap yield curve with cubic spline interpolation.
    
    Args:
        market_swaps: List of market swap quotes
        method: 'linear', 'cubic', or 'natural'
        max_iterations: Maximum iterations
        tolerance: Convergence tolerance
        verbose: Print progress
        
    Returns:
        Tuple of (bootstrapped_curve, convergence_info)
    """
    # Node times at swap maturities
    node_times = np.array([swap.maturity for swap in market_swaps])
    
    # Initial guess: use market swap rates
    yields = np.array([swap.rate for swap in market_swaps])
    
    convergence_info = {
        'iterations': [],
        'max_pv': [],
        'max_delta_yield': []
    }
    
    if verbose:
        print("=" * 70)
        print(f"BOOTSTRAPPING YIELD CURVE ({method.upper()} Interpolation)")
        print("=" * 70)
        print(f"{'Iter':<6} {'Max |PV|':<15} {'Max |Δyield|':<15} {'Status'}")
        print("-" * 70)
    
    for iteration in range(max_iterations):
        # Create curve and evaluate PVs
        curve = InterpolatedYieldCurve(node_times, yields, method=method)
        pvs = evaluate_all_swap_pvs(market_swaps, curve)
        max_pv = np.max(np.abs(pvs))
        
        # Track convergence
        if iteration > 0:
            max_delta = np.max(np.abs(yields - yields_prev))
        else:
            max_delta = np.inf
        
        convergence_info['iterations'].append(iteration)
        convergence_info['max_pv'].append(max_pv)
        convergence_info['max_delta_yield'].append(max_delta)
        
        status = ""
        if max_pv < tolerance:
            status = "✓ Converged"
        
        if verbose:
            print(f"{iteration:<6} {max_pv:<15.2e} {max_delta:<15.2e} {status}")
        
        if max_pv < tolerance:
            if verbose:
                print("-" * 70)
                print(f"Converged in {iteration} iterations!")
            break
        
        # Calculate Jacobian
        jacobian = calculate_jacobian_finite_diff(
            market_swaps, node_times, yields, method=method
        )
        
        # Newton-Raphson update
        try:
            delta_yields = np.linalg.solve(jacobian, pvs)
            yields_prev = yields.copy()
            
            # Use damping for stability (especially with cubic spline)
            damping = 1.0
            if iteration < 5:
                damping = 0.5
            
            yields = yields - damping * delta_yields
            
        except np.linalg.LinAlgError:
            print("WARNING: Jacobian is singular")
            break
    
    final_curve = InterpolatedYieldCurve(node_times, yields, method=method)
    return final_curve, convergence_info


def compare_bootstrap_methods(market_swaps: List[MarketSwap]):
    """
    Bootstrap with both linear and cubic spline, compare results.
    """
    print("\n" + "=" * 70)
    print("COMPARING LINEAR vs CUBIC SPLINE BOOTSTRAPPING")
    print("=" * 70)
    
    # Bootstrap with linear
    print("\n--- LINEAR INTERPOLATION ---")
    curve_linear, info_linear = bootstrap_curve_spline(
        market_swaps, method='linear', verbose=False
    )
    print(f"✓ Converged in {info_linear['iterations'][-1]} iterations")
    print(f"  Final max |PV|: {info_linear['max_pv'][-1]:.2e}")
    
    # Bootstrap with cubic
    print("\n--- CUBIC SPLINE INTERPOLATION ---")
    curve_cubic, info_cubic = bootstrap_curve_spline(
        market_swaps, method='cubic', verbose=False
    )
    print(f"✓ Converged in {info_cubic['iterations'][-1]} iterations")
    print(f"  Final max |PV|: {info_cubic['max_pv'][-1]:.2e}")
    
    # Compare yields at nodes
    print("\n" + "=" * 70)
    print("YIELDS AT NODE POINTS")
    print("=" * 70)
    print(f"{'Maturity':<10} {'Market Rate':<15} {'Linear':<15} {'Cubic':<15} {'Diff (bps)'}")
    print("-" * 70)
    
    for i, swap in enumerate(market_swaps):
        y_linear = curve_linear.node_yields[i]
        y_cubic = curve_cubic.node_yields[i]
        diff_bps = (y_cubic - y_linear) * 10000
        
        print(f"{swap.maturity:>8.0f}Y  {swap.rate:>13.4%}  {y_linear:>13.4%}  "
              f"{y_cubic:>13.4%}  {diff_bps:>11.2f}")
    
    # Compare forward rates
    print("\n" + "=" * 70)
    print("INSTANTANEOUS FORWARD RATES (at 5Y)")
    print("=" * 70)
    
    t = 5.0
    f_linear = curve_linear.instantaneous_forward_rate(t)
    f_cubic = curve_cubic.instantaneous_forward_rate(t)
    
    print(f"Linear:       {f_linear:.4%}")
    print(f"Cubic spline: {f_cubic:.4%}")
    print(f"Difference:   {(f_cubic - f_linear)*10000:.2f} bps")
    
    return curve_linear, curve_cubic


if __name__ == "__main__":
    enable_utf8_stdout()

    print("=" * 70)
    print("CUBIC SPLINE BOOTSTRAPPING EXAMPLE")
    print("=" * 70)
    
    # Create market data
    maturities = [1, 2, 3, 5, 7, 10]
    market_rates = [0.030, 0.032, 0.035, 0.038, 0.040, 0.042]
    
    print("\nMarket Swap Rates:")
    for mat, rate in zip(maturities, market_rates):
        print(f"  {mat}Y: {rate:.3%}")
    
    # Create market swaps
    market_swaps = []
    for maturity, rate in zip(maturities, market_rates):
        fixed_leg = create_annual_leg(0, int(maturity))
        floating_leg = create_quarterly_leg(0, int(maturity))
        market_swaps.append(MarketSwap(maturity, rate, fixed_leg, floating_leg))
    
    # Bootstrap with cubic spline
    curve, info = bootstrap_curve_spline(
        market_swaps, method='cubic', verbose=True
    )
    
    # Verify
    print("\n" + "=" * 70)
    print("VERIFICATION")
    print("=" * 70)
    
    for swap in market_swaps:
        pv = evaluate_swap_pv(swap, curve)
        print(f"{swap.maturity:.0f}Y swap: PV = {pv:.2e}")
    
    # Compare methods
    curve_linear, curve_cubic = compare_bootstrap_methods(market_swaps)
    
    # Plot comparison
    print("\n" + "=" * 70)
    print("Creating comparison plot...")
    print("=" * 70)
    
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    
    t_plot = np.linspace(0, maturities[-1], 200)
    
    # Yield curves
    ax = axes[0]
    y_linear = [curve_linear.yield_at_time(t) for t in t_plot]
    y_cubic = [curve_cubic.yield_at_time(t) for t in t_plot]
    
    ax.plot(t_plot, np.array(y_linear) * 100, 'b-', linewidth=2, label='Linear')
    ax.plot(t_plot, np.array(y_cubic) * 100, 'r-', linewidth=2, label='Cubic spline')
    ax.plot([s.maturity for s in market_swaps],
            [s.rate * 100 for s in market_swaps],
            'go', markersize=8, label='Market rates')
    
    ax.set_xlabel('Maturity (years)')
    ax.set_ylabel('Yield (%)')
    ax.set_title('Bootstrapped Curves')
    ax.grid(True, alpha=0.3)
    ax.legend()
    
    # Forward rates
    ax = axes[1]
    f_linear = [curve_linear.instantaneous_forward_rate(t) for t in t_plot[1:]]
    f_cubic = [curve_cubic.instantaneous_forward_rate(t) for t in t_plot[1:]]
    
    ax.plot(t_plot[1:], np.array(f_linear) * 100, 'b-', linewidth=2, label='Linear')
    ax.plot(t_plot[1:], np.array(f_cubic) * 100, 'r-', linewidth=2, label='Cubic spline')
    
    for mat in maturities:
        ax.axvline(mat, color='gray', linestyle='--', alpha=0.3)
    
    ax.set_xlabel('Maturity (years)')
    ax.set_ylabel('Instantaneous Forward Rate (%)')
    ax.set_title('Forward Rates (Note: Linear has kinks at nodes)')
    ax.grid(True, alpha=0.3)
    ax.legend()
    
    plt.tight_layout()
    plt.savefig(output_path('bootstrap_comparison.png'), dpi=150)
    print("✓ Plot saved to outputs/bootstrap_comparison.png")
    
    print("\n" + "=" * 70)
    print("KEY TAKEAWAY")
    print("=" * 70)
    print("""
Cubic spline produces SMOOTHER forward rates than linear interpolation.

This matters for:
- Options pricing (uses forward rates)
- Hedging (smoother sensitivities)
- Market making (more realistic forward curve)

Trade-off:
- Linear: Simple, no overshooting, but kinked forwards
- Cubic: Smooth forwards, but can overshoot between nodes
    """)
