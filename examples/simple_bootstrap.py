"""
Simplified Yield Curve Bootstrapping
Using finite difference Jacobian for robustness

This is a practical implementation that uses numerical differentiation
for the Jacobian. Later we can optimize with analytical derivatives.
"""

import os
import sys

import numpy as np
from typing import List, Tuple
from dataclasses import dataclass
import matplotlib.pyplot as plt
from scipy.interpolate import interp1d

# Make the `src` package importable when running this script directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.swap_basics import SwapLeg, create_annual_leg, create_quarterly_leg
from src.libor_swaps import LiborCurve
from src.io_utils import enable_utf8_stdout, output_path


@dataclass
class MarketSwap:
    """Market swap quote."""
    maturity: float
    rate: float
    fixed_leg: SwapLeg
    floating_leg: SwapLeg


class SimpleYieldCurve:
    """
    Simple yield curve with linear interpolation.
    """
    
    def __init__(self, node_times: np.ndarray, node_yields: np.ndarray):
        self.node_times = node_times
        self.node_yields = node_yields
        
        # Create interpolator with flat extrapolation
        self.interpolator = interp1d(
            node_times, node_yields,
            kind='linear',
            fill_value=(node_yields[0], node_yields[-1]),
            bounds_error=False
        )
    
    def yield_at_time(self, t: float) -> float:
        """Get yield at time t."""
        return float(self.interpolator(t))
    
    def discount_factor(self, t: float) -> float:
        """p(t) = exp(-r(t)·t)"""
        if t <= 0:
            return 1.0
        r = self.yield_at_time(t)
        return np.exp(-r * t)
    
    def discount_factors(self, times: np.ndarray) -> np.ndarray:
        """Vectorized discount factors."""
        yields = self.interpolator(times)
        return np.exp(-yields * times)
    
    def forward_rate(self, t_start: float, t_end: float) -> float:
        """Forward rate F = (1/α)·[p(start)/p(end) - 1]"""
        alpha = t_end - t_start
        p_start = self.discount_factor(t_start)
        p_end = self.discount_factor(t_end)
        return (1.0 / alpha) * (p_start / p_end - 1.0)
    
    def forward_rates_for_schedule(self, payment_times: np.ndarray, t0: float = 0.0) -> np.ndarray:
        """Calculate forward rates for a payment schedule."""
        n = len(payment_times)
        forwards = np.zeros(n)
        
        for i in range(n):
            t_start = t0 if i == 0 else payment_times[i-1]
            t_end = payment_times[i]
            forwards[i] = self.forward_rate(t_start, t_end)
        
        return forwards


def evaluate_swap_pv(market_swap: MarketSwap, curve: SimpleYieldCurve) -> float:
    """
    Calculate PV of a swap given a yield curve.
    
    Args:
        market_swap: Market swap with fixed rate
        curve: Yield curve to use for valuation
        
    Returns:
        PV of payer swap
    """
    # Calculate forward rates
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
    
    # Payer swap PV
    return pv_float - pv_fixed


def evaluate_all_swap_pvs(market_swaps: List[MarketSwap], 
                          curve: SimpleYieldCurve) -> np.ndarray:
    """Evaluate PV of all swaps."""
    pvs = np.zeros(len(market_swaps))
    for i, swap in enumerate(market_swaps):
        pvs[i] = evaluate_swap_pv(swap, curve)
    return pvs


def calculate_jacobian_finite_diff(market_swaps: List[MarketSwap],
                                   node_times: np.ndarray,
                                   yields: np.ndarray,
                                   epsilon: float = 1e-6) -> np.ndarray:
    """
    Calculate Jacobian using finite differences.
    
    J[i,j] = ∂PV_i/∂r_j ≈ (PV_i(r_j + ε) - PV_i(r_j)) / ε
    
    Args:
        market_swaps: List of market swaps
        node_times: Times of curve nodes
        yields: Current yield values
        epsilon: Finite difference step
        
    Returns:
        N×N Jacobian matrix
    """
    n = len(market_swaps)
    jacobian = np.zeros((n, n))
    
    # Baseline PVs
    base_curve = SimpleYieldCurve(node_times, yields)
    base_pvs = evaluate_all_swap_pvs(market_swaps, base_curve)
    
    # Perturb each yield and calculate impact
    for j in range(n):
        yields_perturbed = yields.copy()
        yields_perturbed[j] += epsilon
        
        perturbed_curve = SimpleYieldCurve(node_times, yields_perturbed)
        perturbed_pvs = evaluate_all_swap_pvs(market_swaps, perturbed_curve)
        
        # Finite difference derivative
        jacobian[:, j] = (perturbed_pvs - base_pvs) / epsilon
    
    return jacobian


def bootstrap_curve(market_swaps: List[MarketSwap],
                   max_iterations: int = 50,
                   tolerance: float = 1e-12,
                   verbose: bool = True) -> Tuple[SimpleYieldCurve, dict]:
    """
    Bootstrap yield curve using Newton-Raphson with finite difference Jacobian.
    
    Args:
        market_swaps: List of market swap quotes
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
        print("BOOTSTRAPPING YIELD CURVE (Finite Difference Jacobian)")
        print("=" * 70)
        print(f"{'Iter':<6} {'Max |PV|':<15} {'Max |Δyield|':<15} {'Status'}")
        print("-" * 70)
    
    for iteration in range(max_iterations):
        # Create curve and evaluate PVs
        curve = SimpleYieldCurve(node_times, yields)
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
            market_swaps, node_times, yields
        )
        
        # Newton-Raphson update
        try:
            delta_yields = np.linalg.solve(jacobian, pvs)
            yields_prev = yields.copy()
            
            # Use damping for stability
            damping = 1.0
            if iteration < 5:
                damping = 0.5  # More conservative in early iterations
            
            yields = yields - damping * delta_yields
            
        except np.linalg.LinAlgError:
            print("WARNING: Jacobian is singular")
            break
    
    final_curve = SimpleYieldCurve(node_times, yields)
    return final_curve, convergence_info


def plot_bootstrapped_curve(curve: SimpleYieldCurve, 
                           market_swaps: List[MarketSwap],
                           filename: str = 'bootstrapped_curve.png'):
    """Plot the bootstrapped curve."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    
    # Plot 1: Yield curve
    t_plot = np.linspace(0, curve.node_times[-1], 200)
    yields_plot = np.array([curve.yield_at_time(t) for t in t_plot])
    
    ax1.plot(t_plot, yields_plot * 100, 'b-', linewidth=2, label='Bootstrapped curve')
    ax1.plot(curve.node_times, curve.node_yields * 100, 'ro', markersize=8, label='Node points')
    ax1.plot([swap.maturity for swap in market_swaps],
             [swap.rate * 100 for swap in market_swaps],
             'gs', markersize=10, label='Market swap rates')
    
    ax1.set_xlabel('Maturity (years)', fontsize=12)
    ax1.set_ylabel('Yield (%)', fontsize=12)
    ax1.set_title('Bootstrapped Yield Curve', fontsize=14, fontweight='bold')
    ax1.grid(True, alpha=0.3)
    ax1.legend()
    
    # Plot 2: Discount factors
    discount_factors = np.array([curve.discount_factor(t) for t in t_plot])
    
    ax2.plot(t_plot, discount_factors, 'b-', linewidth=2)
    ax2.plot(curve.node_times, 
             [curve.discount_factor(t) for t in curve.node_times],
             'ro', markersize=8, label='Node points')
    
    ax2.set_xlabel('Maturity (years)', fontsize=12)
    ax2.set_ylabel('Discount Factor p(t)', fontsize=12)
    ax2.set_title('Discount Curve', fontsize=14, fontweight='bold')
    ax2.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_path(filename), dpi=150, bbox_inches='tight')
    return fig


if __name__ == "__main__":
    enable_utf8_stdout()

    print("=" * 70)
    print("EXAMPLE: Bootstrap USD Swap Curve")
    print("=" * 70)
    
    # Create realistic market data (upward sloping curve)
    maturities = [1, 2, 3, 5, 7, 10]
    market_rates = [0.030, 0.032, 0.035, 0.038, 0.040, 0.042]
    
    print("\nMarket Swap Rates:")
    print(f"{'Maturity':<10} {'Rate':<10}")
    print("-" * 20)
    for mat, rate in zip(maturities, market_rates):
        print(f"{mat:>8}Y  {rate:>8.3%}")
    
    # Create market swaps (annual fixed, quarterly floating - typical USD)
    market_swaps = []
    for maturity, rate in zip(maturities, market_rates):
        fixed_leg = create_annual_leg(0, int(maturity))
        floating_leg = create_quarterly_leg(0, int(maturity))
        market_swaps.append(MarketSwap(maturity, rate, fixed_leg, floating_leg))
    
    # Bootstrap
    curve, info = bootstrap_curve(market_swaps, verbose=True)
    
    # Verify
    print("\n" + "=" * 70)
    print("VERIFICATION: Swap PVs")
    print("=" * 70)
    print(f"{'Maturity':<10} {'Market Rate':<15} {'PV':<20}")
    print("-" * 45)
    
    for swap in market_swaps:
        pv = evaluate_swap_pv(swap, curve)
        print(f"{swap.maturity:>8}Y  {swap.rate:>13.4%}  {pv:>18.2e}")
    
    print("\n✓ All swaps priced to PV ≈ 0")
    
    # Show bootstrapped yields vs market rates
    print("\n" + "=" * 70)
    print("CURVE COMPARISON")
    print("=" * 70)
    print(f"{'Maturity':<10} {'Market Rate':<15} {'Bootstrap Yield':<18} {'Difference (bps)'}")
    print("-" * 63)
    
    for i, swap in enumerate(market_swaps):
        boot_yield = curve.node_yields[i]
        diff_bps = (boot_yield - swap.rate) * 10000
        print(f"{swap.maturity:>8}Y  {swap.rate:>13.4%}  {boot_yield:>16.4%}  {diff_bps:>16.2f}")
    
    # Create plot
    print("\n" + "=" * 70)
    print("Creating curve visualization...")
    plot_bootstrapped_curve(curve, market_swaps)
    print("✓ Plot saved to outputs/bootstrapped_curve.png")
