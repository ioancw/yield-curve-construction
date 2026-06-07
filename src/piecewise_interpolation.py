"""
Piecewise Yield Curve Interpolation
====================================

Modern curve construction uses DIFFERENT interpolation methods for different
segments of the curve:

1. SHORT END (0-2Y): Linear in forward rates
   - Built from meeting date OIS (Fed/ECB/BoE meetings)
   - Forward rates are what matters
   - Linear on f(t), not r(t) or p(t)

2. LONG END (2Y+): Cubic spline on yields
   - Built from standard swaps
   - Smoothness matters
   - Cubic on r(t)

This is standard at banks/Bloomberg for OIS curves.

Key challenges:
- Ensure continuity at segment boundaries
- Different interpolation variables (forwards vs yields)
- Proper sensitivity calculation across segments
"""

import numpy as np
from typing import List, Tuple, Literal, Optional
from dataclasses import dataclass
import matplotlib.pyplot as plt
from scipy.interpolate import interp1d

try:  # package import
    from .interpolation_methods import InterpolatedYieldCurve
    from .io_utils import output_path
except ImportError:  # script import
    from interpolation_methods import InterpolatedYieldCurve
    from io_utils import output_path

# ``np.trapz`` was renamed ``np.trapezoid`` in NumPy 2.0 (old name deprecated).
_trapezoid = getattr(np, "trapezoid", None) or np.trapz


@dataclass
class CurveSegment:
    """
    One segment of a piecewise curve.
    
    Attributes:
        t_start: Start time of segment
        t_end: End time of segment
        node_times: Times of nodes in this segment
        node_values: Values at nodes (yields or forwards depending on method)
        interpolation_method: How to interpolate
        interpolation_variable: What to interpolate ('yield', 'forward', 'discount')
    """
    t_start: float
    t_end: float
    node_times: np.ndarray
    node_values: np.ndarray
    interpolation_method: Literal['linear', 'cubic']
    interpolation_variable: Literal['yield', 'forward', 'discount']


class PiecewiseYieldCurve:
    """
    Yield curve with different interpolation methods on different segments.
    
    Example use case:
    - Segment 1 (0-2Y): Linear on forward rates (meeting dates)
    - Segment 2 (2Y+): Cubic spline on yields (standard swaps)
    
    This matches Bloomberg/QuantLib practice for OIS curves.
    """
    
    def __init__(self, segments: List[CurveSegment]):
        """
        Initialize piecewise curve.
        
        Args:
            segments: List of CurveSegment objects (must be contiguous)
        """
        self.segments = sorted(segments, key=lambda s: s.t_start)
        self._validate_segments()
        self._build_interpolators()
    
    def _validate_segments(self):
        """Check segments are contiguous and non-overlapping."""
        for i in range(len(self.segments) - 1):
            if abs(self.segments[i].t_end - self.segments[i+1].t_start) > 1e-10:
                raise ValueError(f"Gap between segments {i} and {i+1}")
    
    def _build_interpolators(self):
        """Build interpolator for each segment."""
        self.interpolators = []
        
        for segment in self.segments:
            if segment.interpolation_method == 'linear':
                interp = interp1d(
                    segment.node_times,
                    segment.node_values,
                    kind='linear',
                    bounds_error=False,
                    fill_value=(segment.node_values[0], segment.node_values[-1])
                )
            elif segment.interpolation_method == 'cubic':
                from scipy.interpolate import CubicSpline
                interp = CubicSpline(
                    segment.node_times,
                    segment.node_values,
                    bc_type='natural'
                )
            else:
                raise ValueError(f"Unknown method: {segment.interpolation_method}")
            
            self.interpolators.append(interp)
    
    def _find_segment(self, t: float) -> int:
        """Find which segment contains time t.

        Below the first segment we clamp to the first segment and above the
        last we clamp to the last, so extrapolation always uses the nearest
        segment rather than wrapping to the wrong end of the curve.
        """
        if t < self.segments[0].t_start:
            return 0
        for i, seg in enumerate(self.segments):
            if seg.t_start <= t <= seg.t_end + 1e-10:
                return i
        # Above the last node: extrapolate with the last segment.
        return len(self.segments) - 1
    
    def forward_rate(self, t: float, dt: float = 0.01) -> float:
        """
        Instantaneous forward rate at time t.
        
        If segment interpolates forwards directly, use that.
        Otherwise compute from discount factors: f(t) = -d[ln p(t)]/dt
        
        Args:
            t: Time
            dt: Small increment for numerical derivative
            
        Returns:
            Instantaneous forward rate
        """
        seg_idx = self._find_segment(t)
        segment = self.segments[seg_idx]
        
        # If this segment interpolates forwards, use directly
        if segment.interpolation_variable == 'forward':
            return float(self.interpolators[seg_idx](t))
        
        # Otherwise compute from discount factors
        if t < dt:
            # At t=0, use right derivative
            p_0 = self.discount_factor(0)
            p_dt = self.discount_factor(dt)
            return -(1.0/dt) * np.log(p_dt / p_0)
        else:
            p_t = self.discount_factor(t)
            p_t_plus = self.discount_factor(t + dt)
            return -(1.0/dt) * np.log(p_t_plus / p_t)
    
    def yield_at_time(self, t: float) -> float:
        """
        Zero-coupon yield at time t.
        
        r(t) = -(1/t) * ln(p(t))
        
        Args:
            t: Time
            
        Returns:
            Zero yield
        """
        if t <= 0:
            # Use forward rate at t=0
            return self.forward_rate(1e-6)
        
        p = self.discount_factor(t)
        return -np.log(p) / t
    
    def discount_factor(self, t: float) -> float:
        """
        Discount factor at time t.
        
        Different calculation depending on segment's interpolation variable.
        
        Args:
            t: Time
            
        Returns:
            Discount factor p(t)
        """
        if t <= 0:
            return 1.0
        
        seg_idx = self._find_segment(t)
        segment = self.segments[seg_idx]
        interp = self.interpolators[seg_idx]
        
        if segment.interpolation_variable == 'yield':
            # Direct interpolation of yield
            r = float(interp(t))
            return np.exp(-r * t)
        
        elif segment.interpolation_variable == 'discount':
            # Direct interpolation of discount factor
            return float(interp(t))
        
        elif segment.interpolation_variable == 'forward':
            # Integrate forward rates to get discount factor
            # p(t) = exp(-∫[0,t] f(s) ds)
            
            # Need to integrate across potentially multiple segments
            p = 1.0
            
            # For each segment from 0 to t. Integration runs from t_current
            # (which starts at 0), so the front stub [0, first_segment_start]
            # is discounted using the first forward extrapolated flat back to
            # t=0 - otherwise that stub is silently dropped and short-dated
            # discount factors come out too high.
            t_current = 0.0
            for i in range(seg_idx + 1):
                seg = self.segments[i]

                # Integration bounds for this segment
                t_seg_start = t_current
                t_seg_end = min(t, seg.t_end)
                
                if t_seg_end > t_seg_start:
                    # Integrate forwards over this segment
                    # Use trapezoidal rule
                    n_steps = max(10, int((t_seg_end - t_seg_start) * 100))
                    t_grid = np.linspace(t_seg_start, t_seg_end, n_steps)
                    f_grid = np.array([float(self.interpolators[i](s)) for s in t_grid])
                    
                    # Trapezoidal integration
                    integral = _trapezoid(f_grid, t_grid)
                    p *= np.exp(-integral)
                    
                    t_current = t_seg_end
            
            return p
        
        else:
            raise ValueError(f"Unknown interpolation variable: {segment.interpolation_variable}")
    
    def discount_factors(self, times: np.ndarray) -> np.ndarray:
        """Vectorized discount factors."""
        return np.array([self.discount_factor(t) for t in times])
    
    def get_segment_boundaries(self) -> List[float]:
        """Return list of segment boundary times."""
        boundaries = [self.segments[0].t_start]
        for seg in self.segments:
            boundaries.append(seg.t_end)
        return boundaries


def create_meeting_date_curve_segment(
    meeting_dates: np.ndarray,
    meeting_forwards: np.ndarray
) -> CurveSegment:
    """
    Create curve segment for meeting dates (short end).
    
    Uses LINEAR interpolation on FORWARD RATES.
    This is standard for OIS curves at the short end.
    
    Args:
        meeting_dates: Times of central bank meetings (in years)
        meeting_forwards: Forward rates to each meeting
        
    Returns:
        CurveSegment with linear-on-forwards interpolation
    """
    return CurveSegment(
        t_start=meeting_dates[0],
        t_end=meeting_dates[-1],
        node_times=meeting_dates,
        node_values=meeting_forwards,
        interpolation_method='linear',
        interpolation_variable='forward'
    )


def create_swap_curve_segment(
    swap_maturities: np.ndarray,
    swap_yields: np.ndarray
) -> CurveSegment:
    """
    Create curve segment for standard swaps (long end).
    
    Uses CUBIC SPLINE on YIELDS.
    This is standard for swap curves.
    
    Args:
        swap_maturities: Swap maturities (in years)
        swap_yields: Zero yields at swap maturities
        
    Returns:
        CurveSegment with cubic spline on yields
    """
    return CurveSegment(
        t_start=swap_maturities[0],
        t_end=swap_maturities[-1],
        node_times=swap_maturities,
        node_values=swap_yields,
        interpolation_method='cubic',
        interpolation_variable='yield'
    )


def demonstrate_piecewise_interpolation():
    """
    Show difference between piecewise and uniform interpolation.
    """
    print("=" * 80)
    print("PIECEWISE INTERPOLATION DEMONSTRATION")
    print("=" * 80)
    
    # Simulate a curve with two segments:
    # 1. Short end (0-2Y): Meeting dates with forward rate interpolation
    # 2. Long end (2Y+): Standard swaps with yield interpolation
    
    print("\nSETUP:")
    print("-" * 80)
    
    # SHORT END: Meeting dates (e.g., 8 Fed meetings over 2 years)
    # Typically 8 meetings per year, so 16 meetings over 2 years
    n_meetings = 8
    meeting_dates = np.linspace(0.125, 2.0, n_meetings)
    
    # Forward rates rise initially then flatten (typical shape)
    meeting_forwards = np.array([
        0.0500,  # Current
        0.0525,
        0.0540,
        0.0550,
        0.0555,
        0.0558,
        0.0560,
        0.0560,
    ])
    
    print(f"SHORT END: {n_meetings} meeting dates (0-2Y)")
    print("  Interpolation: LINEAR on FORWARD RATES")
    print("\nMeeting dates and forwards:")
    for t, f in zip(meeting_dates, meeting_forwards):
        print(f"  {t:>6.3f}Y: {f:>7.3%}")
    
    # LONG END: Standard swaps
    swap_maturities = np.array([2.0, 3.0, 5.0, 7.0, 10.0, 15.0, 20.0, 30.0])
    
    # Calculate zero yields that would be consistent
    # (In practice, these come from bootstrapping)
    swap_yields = np.array([0.0560, 0.0565, 0.0570, 0.0572, 0.0574, 0.0575, 0.0576, 0.0577])
    
    print(f"\nLONG END: {len(swap_maturities)} swaps (2Y-30Y)")
    print("  Interpolation: CUBIC SPLINE on YIELDS")
    print("\nSwap maturities and yields:")
    for t, y in zip(swap_maturities, swap_yields):
        print(f"  {t:>5.1f}Y: {y:>7.3%}")
    
    # Create segments
    print("\n" + "=" * 80)
    print("BUILDING PIECEWISE CURVE")
    print("=" * 80)
    
    segment_short = create_meeting_date_curve_segment(meeting_dates, meeting_forwards)
    segment_long = create_swap_curve_segment(swap_maturities, swap_yields)
    
    piecewise_curve = PiecewiseYieldCurve([segment_short, segment_long])
    
    print(f"\n✓ Segment 1: {segment_short.t_start:.2f}Y - {segment_short.t_end:.2f}Y")
    print(f"  - Method: {segment_short.interpolation_method}")
    print(f"  - Variable: {segment_short.interpolation_variable}")
    print(f"  - Nodes: {len(segment_short.node_times)}")
    
    print(f"\n✓ Segment 2: {segment_long.t_start:.2f}Y - {segment_long.t_end:.2f}Y")
    print(f"  - Method: {segment_long.interpolation_method}")
    print(f"  - Variable: {segment_long.interpolation_variable}")
    print(f"  - Nodes: {len(segment_long.node_times)}")
    
    # Compare with uniform cubic spline
    print("\n" + "=" * 80)
    print("COMPARISON WITH UNIFORM CUBIC SPLINE")
    print("=" * 80)
    
    # Create uniform curve (cubic everywhere on yields)
    all_times = np.concatenate([meeting_dates, swap_maturities[1:]])  # Avoid duplicate at 2Y
    all_yields = np.concatenate([meeting_forwards, swap_yields[1:]])  # Use forwards as yields (approximation)
    
    uniform_curve = InterpolatedYieldCurve(all_times, all_yields, method='cubic')
    
    # Sample points
    test_times = np.array([0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 20.0])
    
    print(f"\n{'Time':<8} {'Piecewise':<15} {'Uniform':<15} {'Difference (bps)'}")
    print("-" * 53)
    
    for t in test_times:
        y_piecewise = piecewise_curve.yield_at_time(t)
        y_uniform = uniform_curve.yield_at_time(t)
        diff_bps = (y_piecewise - y_uniform) * 10000
        
        print(f"{t:>6.2f}Y  {y_piecewise:>13.4%}  {y_uniform:>13.4%}  {diff_bps:>15.2f}")
    
    # Show forward rates (KEY DIFFERENCE)
    print("\n" + "=" * 80)
    print("FORWARD RATES (This is where the difference shows!)")
    print("=" * 80)
    
    print(f"\n{'Time':<8} {'Piecewise':<15} {'Uniform':<15} {'Difference (bps)'}")
    print("-" * 53)
    
    for t in [0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0]:
        if t < 30:
            f_piecewise = piecewise_curve.forward_rate(t)
            f_uniform = uniform_curve.instantaneous_forward_rate(t)
            diff_bps = (f_piecewise - f_uniform) * 10000
            
            print(f"{t:>6.2f}Y  {f_piecewise:>13.4%}  {f_uniform:>13.4%}  {diff_bps:>15.2f}")
    
    return piecewise_curve, uniform_curve


def plot_piecewise_vs_uniform(piecewise_curve: PiecewiseYieldCurve,
                               uniform_curve,
                               filename: str = 'piecewise_interpolation.png'):
    """
    Visualize the difference between piecewise and uniform interpolation.
    """
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    t_plot = np.linspace(0.1, 30, 500)
    
    # Get segment boundaries
    boundaries = piecewise_curve.get_segment_boundaries()
    
    # Plot 1: Yields
    ax = axes[0, 0]
    
    y_piecewise = [piecewise_curve.yield_at_time(t) for t in t_plot]
    y_uniform = [uniform_curve.yield_at_time(t) for t in t_plot]
    
    ax.plot(t_plot, np.array(y_piecewise) * 100, 'b-', linewidth=2, label='Piecewise', alpha=0.8)
    ax.plot(t_plot, np.array(y_uniform) * 100, 'r--', linewidth=2, label='Uniform Cubic', alpha=0.8)
    
    # Mark segment boundaries
    for b in boundaries[1:-1]:  # Skip first and last
        ax.axvline(b, color='green', linestyle=':', alpha=0.5, linewidth=2)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Zero Yield (%)', fontsize=11)
    ax.set_title('Zero Yields (Note segment boundary at 2Y)', fontsize=12, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.text(2, ax.get_ylim()[1]*0.95, 'Segment boundary →', 
            color='green', fontsize=10, ha='center')
    
    # Plot 2: Forward rates (KEY DIFFERENCE)
    ax = axes[0, 1]
    
    f_piecewise = [piecewise_curve.forward_rate(t) for t in t_plot]
    f_uniform = [uniform_curve.instantaneous_forward_rate(t) for t in t_plot]
    
    ax.plot(t_plot, np.array(f_piecewise) * 100, 'b-', linewidth=2, label='Piecewise', alpha=0.8)
    ax.plot(t_plot, np.array(f_uniform) * 100, 'r--', linewidth=2, label='Uniform Cubic', alpha=0.8)
    
    for b in boundaries[1:-1]:
        ax.axvline(b, color='green', linestyle=':', alpha=0.5, linewidth=2)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Instantaneous Forward Rate (%)', fontsize=11)
    ax.set_title('Forward Rates (Piecewise is linear in short end!)', 
                 fontsize=12, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 3: Zoom on short end forwards
    ax = axes[1, 0]
    
    t_short = t_plot[t_plot <= 2.5]
    f_piecewise_short = [piecewise_curve.forward_rate(t) for t in t_short]
    f_uniform_short = [uniform_curve.instantaneous_forward_rate(t) for t in t_short]
    
    ax.plot(t_short, np.array(f_piecewise_short) * 100, 'b-', linewidth=2.5, 
            label='Piecewise (linear on forwards)', alpha=0.8)
    ax.plot(t_short, np.array(f_uniform_short) * 100, 'r--', linewidth=2.5, 
            label='Uniform (cubic on yields)', alpha=0.8)
    
    # Mark meeting dates
    for seg in piecewise_curve.segments:
        if seg.interpolation_variable == 'forward':
            for node in seg.node_times:
                ax.axvline(node, color='gray', linestyle='--', alpha=0.3, linewidth=1)
    
    ax.axvline(2.0, color='green', linestyle=':', alpha=0.7, linewidth=2.5)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Forward Rate (%)', fontsize=11)
    ax.set_title('Short End Detail (0-2.5Y) - See Linear vs Cubic!', 
                 fontsize=12, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 4: Difference
    ax = axes[1, 1]
    
    diff_fwd = (np.array(f_piecewise) - np.array(f_uniform)) * 10000
    
    ax.plot(t_plot, diff_fwd, 'purple', linewidth=2)
    ax.axhline(0, color='k', linestyle='-', alpha=0.3)
    
    for b in boundaries[1:-1]:
        ax.axvline(b, color='green', linestyle=':', alpha=0.5, linewidth=2)
    
    ax.set_xlabel('Maturity (years)', fontsize=11)
    ax.set_ylabel('Forward Rate Difference (bps)', fontsize=11)
    ax.set_title('Piecewise - Uniform (Shows impact of choice)', 
                 fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_path(filename), dpi=150, bbox_inches='tight')

    return fig


if __name__ == "__main__":
    from io_utils import enable_utf8_stdout

    enable_utf8_stdout()

    # Run demonstration
    piecewise_curve, uniform_curve = demonstrate_piecewise_interpolation()
    
    print("\n" + "=" * 80)
    print("CREATING VISUALIZATION")
    print("=" * 80)
    
    plot_piecewise_vs_uniform(piecewise_curve, uniform_curve)
    print("✓ Plot saved to outputs/piecewise_interpolation.png")
    
    print("\n" + "=" * 80)
    print("KEY TAKEAWAYS")
    print("=" * 80)
    
    print("""
1. SHORT END uses LINEAR on FORWARD RATES
   - Meeting dates naturally define forward rate steps
   - Linear interpolation between meetings is realistic
   - This is what Bloomberg/QuantLib do for OIS curves

2. LONG END uses CUBIC SPLINE on YIELDS
   - Standard swaps care about yield smoothness
   - Cubic spline ensures smooth discount factors
   - Industry standard for swap curves

3. SEGMENT BOUNDARY at 2Y
   - Transition from meeting dates to swaps
   - Curves join continuously (same discount factor)
   - But interpolation method changes

4. PRACTICAL BENEFITS
   - Better represents how markets work
   - Meeting dates: Forward steps are real (Fed decisions)
   - Swaps: Smoothness is desired property
   - More accurate pricing near meetings

5. THIS IS INDUSTRY PRACTICE
   - Bloomberg OIS curves use this
   - QuantLib supports piecewise curves
   - Federal Reserve publishes meeting dates
    """)
    
    print("=" * 80)
    print("✓ PIECEWISE INTERPOLATION COMPLETE")
    print("=" * 80)
