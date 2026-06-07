"""
Yield Curve Interpolation Methods
==================================

Implements multiple interpolation schemes for yield curves:
1. Linear interpolation (simple, no overshooting)
2. Cubic spline (smooth, C2 continuous)
3. Comparison and visualization

Based on OpenGamma Section 3.2: Interpolator Sensitivity
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy.interpolate import interp1d, CubicSpline
from typing import Literal, Tuple
from dataclasses import dataclass

try:  # package import
    from .io_utils import output_path
except ImportError:  # script import
    from io_utils import output_path


class InterpolatedYieldCurve:
    """
    Yield curve with pluggable interpolation method.
    
    Supports:
    - Linear interpolation
    - Cubic spline interpolation
    - Natural cubic spline (zero second derivative at boundaries)
    """
    
    def __init__(self, 
                 node_times: np.ndarray, 
                 node_yields: np.ndarray,
                 method: Literal['linear', 'cubic', 'natural'] = 'linear'):
        """
        Initialize yield curve with chosen interpolation.
        
        Args:
            node_times: Times of curve nodes (years)
            node_yields: Yields at nodes
            method: Interpolation method
                - 'linear': Linear interpolation (simple, no overshooting)
                - 'cubic': Cubic spline (smooth, might overshoot)
                - 'natural': Natural cubic spline (zero curvature at ends)
        """
        self.node_times = node_times
        self.node_yields = node_yields
        self.method = method
        
        if method == 'linear':
            self.interpolator = interp1d(
                node_times, node_yields,
                kind='linear',
                fill_value=(node_yields[0], node_yields[-1]),
                bounds_error=False
            )
        elif method == 'cubic':
            # Cubic spline with "not-a-knot" boundary conditions
            self.interpolator = CubicSpline(
                node_times, node_yields,
                bc_type='not-a-knot',
                extrapolate=True
            )
        elif method == 'natural':
            # Natural cubic spline (zero second derivative at boundaries)
            self.interpolator = CubicSpline(
                node_times, node_yields,
                bc_type='natural',
                extrapolate=True
            )
        else:
            raise ValueError(f"Unknown method: {method}")
    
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
    
    def instantaneous_forward_rate(self, t: float, dt: float = 1e-4) -> float:
        """
        Instantaneous forward rate f(t) = -d[ln p(t)]/dt.
        
        This is approximately: f(t) ≈ r(t) + t·dr(t)/dt
        
        Args:
            t: Time point
            dt: Small increment for numerical derivative
        """
        if t <= 0:
            return self.yield_at_time(0)
        
        p_t = self.discount_factor(t)
        p_t_plus_dt = self.discount_factor(t + dt)
        
        # f(t) = -(1/dt)·ln(p(t+dt)/p(t))
        return -(1.0 / dt) * np.log(p_t_plus_dt / p_t)
    
    def forward_rates_for_schedule(self, payment_times: np.ndarray, t0: float = 0.0) -> np.ndarray:
        """Calculate forward rates for a payment schedule."""
        n = len(payment_times)
        forwards = np.zeros(n)
        
        for i in range(n):
            t_start = t0 if i == 0 else payment_times[i-1]
            t_end = payment_times[i]
            forwards[i] = self.forward_rate(t_start, t_end)
        
        return forwards


def compare_interpolation_methods(node_times: np.ndarray,
                                  node_yields: np.ndarray,
                                  filename: str = 'interpolation_comparison.png'):
    """
    Compare linear vs cubic spline interpolation.
    
    Shows:
    1. Yield curves
    2. Discount curves
    3. Instantaneous forward rates
    """
    # Create curves with different interpolation methods
    linear_curve = InterpolatedYieldCurve(node_times, node_yields, method='linear')
    cubic_curve = InterpolatedYieldCurve(node_times, node_yields, method='cubic')
    natural_curve = InterpolatedYieldCurve(node_times, node_yields, method='natural')
    
    # Fine grid for plotting
    t_min = 0
    t_max = node_times[-1]
    t_plot = np.linspace(t_min, t_max, 500)
    
    # Evaluate on grid
    yields_linear = np.array([linear_curve.yield_at_time(t) for t in t_plot])
    yields_cubic = np.array([cubic_curve.yield_at_time(t) for t in t_plot])
    yields_natural = np.array([natural_curve.yield_at_time(t) for t in t_plot])
    
    df_linear = np.array([linear_curve.discount_factor(t) for t in t_plot])
    df_cubic = np.array([cubic_curve.discount_factor(t) for t in t_plot])
    df_natural = np.array([natural_curve.discount_factor(t) for t in t_plot])
    
    fwd_linear = np.array([linear_curve.instantaneous_forward_rate(t) for t in t_plot[1:]])
    fwd_cubic = np.array([cubic_curve.instantaneous_forward_rate(t) for t in t_plot[1:]])
    fwd_natural = np.array([natural_curve.instantaneous_forward_rate(t) for t in t_plot[1:]])
    
    # Create comparison plot
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Plot 1: Yield curves
    ax = axes[0, 0]
    ax.plot(t_plot, yields_linear * 100, 'b-', linewidth=2, label='Linear', alpha=0.8)
    ax.plot(t_plot, yields_cubic * 100, 'r-', linewidth=2, label='Cubic spline', alpha=0.8)
    ax.plot(t_plot, yields_natural * 100, 'g-', linewidth=2, label='Natural cubic', alpha=0.8)
    ax.plot(node_times, node_yields * 100, 'ko', markersize=8, label='Node points')
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Yield (%)', fontsize=11)
    ax.set_title('Yield Curves - Different Interpolations', fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.legend()
    
    # Plot 2: Discount curves
    ax = axes[0, 1]
    ax.plot(t_plot, df_linear, 'b-', linewidth=2, label='Linear', alpha=0.8)
    ax.plot(t_plot, df_cubic, 'r-', linewidth=2, label='Cubic spline', alpha=0.8)
    ax.plot(t_plot, df_natural, 'g-', linewidth=2, label='Natural cubic', alpha=0.8)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Discount Factor p(t)', fontsize=11)
    ax.set_title('Discount Curves', fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.legend()
    
    # Plot 3: Instantaneous forwards (KEY DIFFERENCE!)
    ax = axes[1, 0]
    ax.plot(t_plot[1:], fwd_linear * 100, 'b-', linewidth=2, label='Linear', alpha=0.8)
    ax.plot(t_plot[1:], fwd_cubic * 100, 'r-', linewidth=2, label='Cubic spline', alpha=0.8)
    ax.plot(t_plot[1:], fwd_natural * 100, 'g-', linewidth=2, label='Natural cubic', alpha=0.8)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Instantaneous Forward Rate (%)', fontsize=11)
    ax.set_title('Instantaneous Forward Rates (Shows Key Difference!)', 
                 fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.legend()
    
    # Plot 4: Zoom on forward rates around first few nodes
    ax = axes[1, 1]
    zoom_mask = t_plot[1:] <= node_times[3] if len(node_times) > 3 else t_plot[1:] <= node_times[-1]
    ax.plot(t_plot[1:][zoom_mask], fwd_linear[zoom_mask] * 100, 'b-', linewidth=2, label='Linear')
    ax.plot(t_plot[1:][zoom_mask], fwd_cubic[zoom_mask] * 100, 'r-', linewidth=2, label='Cubic')
    ax.plot(t_plot[1:][zoom_mask], fwd_natural[zoom_mask] * 100, 'g-', linewidth=2, label='Natural')
    
    # Mark node locations
    for nt in node_times[:4]:
        if nt <= node_times[3] if len(node_times) > 3 else nt <= node_times[-1]:
            ax.axvline(nt, color='gray', linestyle='--', alpha=0.3)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Instantaneous Forward Rate (%)', fontsize=11)
    ax.set_title('Forward Rates - Zoomed (See the "Kinks"!)', fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.legend()
    
    plt.tight_layout()
    plt.savefig(output_path(filename), dpi=150, bbox_inches='tight')

    return fig


@dataclass
class InterpolationComparison:
    """Results of comparing interpolation methods."""
    method: str
    max_forward_jump: float
    forward_smoothness: float
    description: str


def analyze_interpolation_quality(node_times: np.ndarray,
                                  node_yields: np.ndarray) -> list[InterpolationComparison]:
    """
    Analyze quality metrics for different interpolation methods.
    
    Key metrics:
    - Max forward rate jump (at nodes)
    - Forward rate smoothness (variance of second derivative)
    """
    methods = ['linear', 'cubic', 'natural']
    results = []
    
    for method in methods:
        curve = InterpolatedYieldCurve(node_times, node_yields, method=method)
        
        # Calculate forward rate jumps at nodes
        forward_jumps = []
        for i in range(1, len(node_times) - 1):
            t = node_times[i]
            eps = 1e-6
            
            f_before = curve.instantaneous_forward_rate(t - eps)
            f_after = curve.instantaneous_forward_rate(t + eps)
            jump = abs(f_after - f_before)
            forward_jumps.append(jump)
        
        max_jump = max(forward_jumps) if forward_jumps else 0
        
        # Calculate forward rate smoothness
        t_dense = np.linspace(node_times[0], node_times[-1], 1000)
        forwards = np.array([curve.instantaneous_forward_rate(t) for t in t_dense[1:]])
        
        # Variance of second derivative (approximate)
        second_deriv = np.diff(np.diff(forwards))
        smoothness = np.std(second_deriv)
        
        # Description
        if method == 'linear':
            desc = "Simple, no overshooting, but forward rates have kinks at nodes"
        elif method == 'cubic':
            desc = "Smooth (C2), but can overshoot between nodes"
        else:  # natural
            desc = "Smooth (C2), zero curvature at boundaries"
        
        results.append(InterpolationComparison(
            method=method,
            max_forward_jump=max_jump,
            forward_smoothness=smoothness,
            description=desc
        ))
    
    return results


if __name__ == "__main__":
    from io_utils import enable_utf8_stdout

    enable_utf8_stdout()

    print("=" * 80)
    print("INTERPOLATION METHODS COMPARISON")
    print("=" * 80)
    
    # Create a realistic curve with some curvature
    node_times = np.array([0.5, 1, 2, 3, 5, 7, 10, 15, 20, 30])
    node_yields = np.array([0.025, 0.028, 0.032, 0.035, 0.038, 0.040, 0.042, 0.043, 0.044, 0.045])
    
    print("\nNode points:")
    print(f"{'Time':<8} {'Yield':<10}")
    print("-" * 18)
    for t, y in zip(node_times, node_yields):
        print(f"{t:>6.1f}Y  {y:>8.3%}")
    
    # Compare methods
    print("\n" + "=" * 80)
    print("QUALITY METRICS")
    print("=" * 80)
    
    results = analyze_interpolation_quality(node_times, node_yields)
    
    print(f"\n{'Method':<15} {'Max Fwd Jump':<18} {'Fwd Smoothness':<18}")
    print("-" * 51)
    for result in results:
        print(f"{result.method:<15} {result.max_forward_jump:<18.6f} {result.forward_smoothness:<18.6f}")
    
    print("\n" + "=" * 80)
    print("INTERPRETATION")
    print("=" * 80)
    
    for result in results:
        print(f"\n{result.method.upper()}:")
        print(f"  {result.description}")
    
    # Key insight
    print("\n" + "=" * 80)
    print("KEY INSIGHT: Forward Rates")
    print("=" * 80)
    
    print("""
Linear interpolation creates KINKS in forward rates at each node.
This is because:
  - Yield curve has continuous first derivative (slope changes smoothly)
  - But second derivative is discontinuous (curvature jumps)
  - Forward rate = yield + t·(dy/dt), so it inherits the discontinuity

Cubic spline creates SMOOTH forward rates:
  - C2 continuous (continuous second derivative)
  - Forward rates have no kinks
  - But can overshoot between nodes

Natural cubic spline:
  - Also C2 continuous
  - Forces zero curvature at boundaries
  - Often better for extrapolation
    """)
    
    # Create visualization
    print("=" * 80)
    print("Creating comparison plot...")
    print("=" * 80)
    
    compare_interpolation_methods(node_times, node_yields)
    print("✓ Plot saved to outputs/interpolation_comparison.png")
    
    # Show specific example of forward rate calculation
    print("\n" + "=" * 80)
    print("EXAMPLE: 3M Forward Rates")
    print("=" * 80)
    
    print("\nCalculating 3-month forward rates at different times:")
    print(f"{'Time':<8} {'Linear':<12} {'Cubic':<12} {'Natural':<12}")
    print("-" * 44)
    
    linear_curve = InterpolatedYieldCurve(node_times, node_yields, 'linear')
    cubic_curve = InterpolatedYieldCurve(node_times, node_yields, 'cubic')
    natural_curve = InterpolatedYieldCurve(node_times, node_yields, 'natural')
    
    test_times = [0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0]
    for t in test_times:
        if t + 0.25 <= node_times[-1]:
            f_linear = linear_curve.forward_rate(t, t + 0.25)
            f_cubic = cubic_curve.forward_rate(t, t + 0.25)
            f_natural = natural_curve.forward_rate(t, t + 0.25)
            
            print(f"{t:>6.1f}Y  {f_linear:>10.4%}  {f_cubic:>10.4%}  {f_natural:>10.4%}")
    
    print("\n✓ Notice how cubic and natural are smoother near nodes")
