"""
SOFR/RFR Curve Construction
============================

SOFR (Secured Overnight Financing Rate) has replaced USD LIBOR.
This module implements:
1. SOFR compounding mechanics (daily compound over periods)
2. SOFR futures contracts (1M and 3M)
3. SOFR swaps (fixed vs compounded SOFR)
4. SOFR curve bootstrapping

Key Differences from LIBOR:
- SOFR is overnight (vs 3M term rate)
- No credit spread (secured vs unsecured)
- Payment in arrears (know rate at payment time)
- Compounding required (not simple rate)
- Single curve (projection = discounting)

Based on ARRC conventions and market practice post-2023.
"""

import numpy as np
from typing import List, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
import matplotlib.pyplot as plt

try:  # package import
    from .swap_basics import SwapLeg
    from .interpolation_methods import InterpolatedYieldCurve
except ImportError:  # script import
    from swap_basics import SwapLeg
    from interpolation_methods import InterpolatedYieldCurve


@dataclass
class SOFRFixing:
    """
    Historical SOFR fixing.
    
    In practice, you'd get these from Bloomberg/FRED.
    For bootstrapping, we only need forward rates.
    """
    date: datetime
    rate: float  # Annualized rate (e.g., 0.05 for 5%)


class SOFRCurve:
    """
    SOFR/RFR discount curve.
    
    Key properties:
    - Overnight rate curve
    - Used for both projection and discounting (single curve)
    - No tenor basis (unlike LIBOR which has 1M, 3M, 6M curves)
    """
    
    def __init__(self, curve: InterpolatedYieldCurve):
        """
        Initialize from interpolated yield curve.
        
        Args:
            curve: Yield curve (can be linear or cubic spline)
        """
        self.curve = curve
    
    def discount_factor(self, t: float) -> float:
        """Discount factor p(t) = exp(-r(t)·t)"""
        return self.curve.discount_factor(t)
    
    def discount_factors(self, times: np.ndarray) -> np.ndarray:
        """Vectorized discount factors."""
        return self.curve.discount_factors(times)
    
    def overnight_rate(self, t: float) -> float:
        """
        Overnight SOFR rate at time t (forward).
        
        This is the instantaneous forward rate:
        f(t) = -d[ln p(t)]/dt
        """
        return self.curve.instantaneous_forward_rate(t)
    
    def compounded_rate(self, t_start: float, t_end: float, 
                       num_days: Optional[int] = None) -> float:
        """
        Compounded SOFR rate over a period.
        
        SOFR compounds daily. The rate over [t_start, t_end] is:
        
        (1 + r_compound)^α = ∏(1 + r_i · δ_i)
        
        where r_i is daily SOFR and δ_i = 1/360 (ACT/360 convention)
        
        For forward rates, we use:
        (1 + r_compound)^α = p(t_start) / p(t_end)
        
        So: r_compound = [p(t_start)/p(t_end) - 1] / α
        
        Args:
            t_start: Start time (years)
            t_end: End time (years)
            num_days: Number of business days (for exact calc; if None, uses year fraction)
            
        Returns:
            Annualized compounded rate
        """
        # Use discount factors (this is the forward compounded rate)
        p_start = self.discount_factor(t_start)
        p_end = self.discount_factor(t_end)
        
        # Year fraction (ACT/360 for SOFR)
        alpha = t_end - t_start
        
        # Compounded rate
        rate = (p_start / p_end - 1.0) / alpha
        
        return rate
    
    def average_sofr(self, t_start: float, t_end: float) -> float:
        """
        Simple average of daily SOFR over period.
        
        Used in some SOFR futures. Not the same as compounded!
        
        Approximation: Average ≈ compounded for short periods
        """
        # For short periods, average ≈ compounded
        # For exact calculation, would need daily rates
        return self.compounded_rate(t_start, t_end)


@dataclass 
class SOFRFuture:
    """
    SOFR Futures contract (CME Group).
    
    Two types:
    1. 1-Month SOFR Futures (SR1, SR3)
    2. 3-Month SOFR Futures (SR3)
    
    Key features:
    - Cash settled
    - Price = 100 - implied rate
    - Reference: Compounded SOFR over contract period
    - No convexity adjustment needed (unlike Eurodollar)
    """
    
    contract_code: str      # e.g., "SR3H24" (March 2024 3M SOFR)
    t_start: float          # Start of reference period (years)
    t_end: float            # End of reference period (years)
    price: float            # Market price (e.g., 94.50)
    tenor_months: int       # 1 or 3
    
    @property
    def implied_rate(self) -> float:
        """Implied SOFR rate from futures price."""
        return (100.0 - self.price) / 100.0
    
    @property
    def period_length(self) -> float:
        """Length of reference period in years."""
        return self.t_end - self.t_start


def value_sofr_future(future: SOFRFuture, 
                      sofr_curve: SOFRCurve,
                      notional: float = 1_000_000) -> float:
    """
    Value a SOFR futures contract.
    
    A SOFR future settles to:
    Final Settlement Price = 100 - (Compounded SOFR over period)
    
    Mark-to-market value:
    PV = Notional × Period × (Curve_Rate - Traded_Price)
    
    Args:
        future: SOFRFuture contract
        sofr_curve: SOFR curve for valuation
        notional: Contract notional (default $1M)
        
    Returns:
        Present value of futures position
    """
    # Get compounded SOFR from curve
    curve_rate = sofr_curve.compounded_rate(future.t_start, future.t_end)
    
    # Implied rate from market price
    market_rate = future.implied_rate
    
    # Period length (ACT/360)
    alpha = future.period_length
    
    # Mark-to-market: gain if curve rate > market rate
    # (You're long at market_rate, curve says it should be curve_rate)
    pv = notional * alpha * (curve_rate - market_rate)
    
    return pv


@dataclass
class SOFRSwap:
    """
    SOFR OIS (Overnight Index Swap).
    
    Structure:
    - Fixed leg: Pay/receive fixed rate on notional
    - Floating leg: Receive/pay compounded SOFR
    
    Key difference from LIBOR swaps:
    - Floating = compounded SOFR in arrears (known at payment)
    - No forward projection needed (rate is known when you pay)
    - Single curve (SOFR for both projection and discounting)
    
    Market conventions (ARRC):
    - Fixed: Annual or Semi-annual, ACT/360
    - Floating: Compounded SOFR, payment in arrears, ACT/360
    """
    
    maturity: float         # Swap maturity in years
    fixed_rate: float       # Fixed rate (annualized)
    fixed_leg: SwapLeg      # Fixed payment schedule
    floating_leg: SwapLeg   # Floating payment schedule
    notional: float = 1.0   # Notional (default 1)


def value_sofr_swap(swap: SOFRSwap, sofr_curve: SOFRCurve) -> float:
    """
    Value a SOFR swap (payer = pay fixed, receive floating).
    
    PV_fixed = Σ k · α_i · p(t_i)
    PV_float = Σ r_compound_i · α_i · p(t_i)
    
    where r_compound_i is compounded SOFR over [t_{i-1}, t_i]
    
    For forward valuation:
    r_compound_i = [p(t_{i-1}) / p(t_i) - 1] / α_i
    
    So: PV_float = Σ [p(t_{i-1}) - p(t_i)]
                 = p(t_0) - p(t_N)
    
    This is the same as equation (7) from the paper!
    
    Args:
        swap: SOFRSwap object
        sofr_curve: SOFR curve
        
    Returns:
        PV of payer swap (receive floating - pay fixed)
    """
    # Fixed leg PV
    discount_factors_fixed = sofr_curve.discount_factors(swap.fixed_leg.payment_times)
    pv_fixed = np.sum(
        swap.fixed_rate * 
        swap.fixed_leg.accrual_fractions * 
        discount_factors_fixed
    )
    
    # Floating leg PV: sum of compounded SOFR over each period, discounted.
    # For a single curve this telescopes to p(0) - p(T_N); the explicit loop
    # is kept because it generalises to non-flat accrual schedules.
    pv_float = 0.0
    t_prev = 0.0  # Start of swap

    for i, t in enumerate(swap.floating_leg.payment_times):
        # Compounded rate over period
        compounded = sofr_curve.compounded_rate(t_prev, t)
        alpha = swap.floating_leg.accrual_fractions[i]
        df = sofr_curve.discount_factor(t)

        pv_float += compounded * alpha * df
        t_prev = t

    # Return payer swap PV
    return pv_float - pv_fixed


def calculate_par_sofr_swap_rate(fixed_leg: SwapLeg,
                                 floating_leg: SwapLeg,
                                 sofr_curve: SOFRCurve) -> float:
    """
    Calculate par SOFR swap rate.
    
    For SOFR swaps (single curve), this simplifies to:
    
    k = [p(0) - p(T)] / Σ(α_i · p(t_i))
    
    Same as equation (7) from paper!
    
    Args:
        fixed_leg: Fixed payment schedule
        floating_leg: Floating payment schedule
        sofr_curve: SOFR curve
        
    Returns:
        Par swap rate
    """
    # Numerator: p(0) - p(T)
    p_start = sofr_curve.discount_factor(0)
    p_end = sofr_curve.discount_factor(floating_leg.payment_times[-1])
    numerator = p_start - p_end
    
    # Denominator: annuity
    discount_factors = sofr_curve.discount_factors(fixed_leg.payment_times)
    denominator = np.sum(fixed_leg.accrual_fractions * discount_factors)
    
    return numerator / denominator


@dataclass
class MarketSOFRInstrument:
    """Market quote for a SOFR instrument."""
    instrument_type: str  # 'future' or 'swap'
    maturity: float       # For swaps; t_end for futures
    rate_or_price: float  # Rate for swaps, price for futures
    t_start: float = 0.0  # For futures
    tenor_months: int = 3 # For futures


class SOFRCurveBootstrapper:
    """
    Bootstrap a SOFR curve from market instruments.
    
    Instruments used (in order):
    1. SOFR futures (1M and 3M) - out to 2-3 years
    2. SOFR swaps - 2Y to 30Y
    
    Unlike LIBOR:
    - Single curve (no separate projection curve)
    - No convexity adjustment on futures
    - Simpler bootstrapping (no basis issues)
    """
    
    def __init__(self, 
                 sofr_futures: List[SOFRFuture],
                 sofr_swaps: List[SOFRSwap],
                 interpolation: str = 'cubic'):
        """
        Initialize bootstrapper.
        
        Args:
            sofr_futures: List of SOFR futures contracts
            sofr_swaps: List of SOFR swaps
            interpolation: 'linear', 'cubic', or 'natural'
        """
        self.futures = sofr_futures
        self.swaps = sofr_swaps
        self.interpolation = interpolation
        
        # Build node times
        self.node_times = self._build_node_times()
        self.n_instruments = len(self.node_times)
    
    def _build_node_times(self) -> np.ndarray:
        """
        Build curve node times from instruments.
        
        Futures: Use t_end of each contract
        Swaps: Use maturity of each swap
        """
        times = []
        
        # Add futures end times
        for future in self.futures:
            times.append(future.t_end)
        
        # Add swap maturities
        for swap in self.swaps:
            times.append(swap.maturity)
        
        return np.array(sorted(set(times)))
    
    def _evaluate_instruments(self, yields: np.ndarray) -> np.ndarray:
        """
        Evaluate all instruments on current curve.
        
        For bootstrapping, we want:
        - Futures: PV = 0 (fair value)
        - Swaps: PV = 0 (par swaps)
        
        Args:
            yields: Current yield estimates at nodes
            
        Returns:
            Array of instrument values (target: all zeros)
        """
        # Create curve
        curve_interp = InterpolatedYieldCurve(
            self.node_times, yields, method=self.interpolation
        )
        curve = SOFRCurve(curve_interp)
        
        values = []
        
        # Evaluate futures
        for future in self.futures:
            pv = value_sofr_future(future, curve)
            values.append(pv)
        
        # Evaluate swaps
        for swap in self.swaps:
            pv = value_sofr_swap(swap, curve)
            values.append(pv)
        
        return np.array(values)
    
    def _calculate_jacobian(self, yields: np.ndarray, 
                           epsilon: float = 1e-6) -> np.ndarray:
        """Calculate Jacobian via finite differences."""
        n = self.n_instruments
        jacobian = np.zeros((n, n))
        
        base_values = self._evaluate_instruments(yields)
        
        for j in range(n):
            yields_perturbed = yields.copy()
            yields_perturbed[j] += epsilon
            
            perturbed_values = self._evaluate_instruments(yields_perturbed)
            jacobian[:, j] = (perturbed_values - base_values) / epsilon
        
        return jacobian
    
    def bootstrap(self,
                 max_iterations: int = 50,
                 tolerance: float = 1e-12,
                 verbose: bool = True) -> Tuple[SOFRCurve, dict]:
        """
        Bootstrap SOFR curve using Newton-Raphson.
        
        Returns:
            Tuple of (SOFRCurve, convergence_info)
        """
        # Initial guess: use instrument rates
        initial_yields = []
        for future in self.futures:
            initial_yields.append(future.implied_rate)
        for swap in self.swaps:
            initial_yields.append(swap.fixed_rate)
        
        yields = np.array(initial_yields[:self.n_instruments])
        
        if verbose:
            print("=" * 70)
            print("BOOTSTRAPPING SOFR CURVE")
            print("=" * 70)
            print(f"Instruments: {len(self.futures)} futures + {len(self.swaps)} swaps")
            print(f"Interpolation: {self.interpolation}")
            print(f"\n{'Iter':<6} {'Max |PV|':<15} {'Max |Δyield|':<15} {'Status'}")
            print("-" * 70)
        
        convergence_info = {
            'iterations': [],
            'max_pv': [],
            'max_delta_yield': []
        }
        
        for iteration in range(max_iterations):
            # Evaluate instruments
            pvs = self._evaluate_instruments(yields)
            max_pv = np.max(np.abs(pvs))
            
            if iteration > 0:
                max_delta = np.max(np.abs(yields - yields_prev))
            else:
                max_delta = np.inf
            
            convergence_info['iterations'].append(iteration)
            convergence_info['max_pv'].append(max_pv)
            convergence_info['max_delta_yield'].append(max_delta)
            
            status = "✓ Converged" if max_pv < tolerance else ""
            
            if verbose:
                print(f"{iteration:<6} {max_pv:<15.2e} {max_delta:<15.2e} {status}")
            
            if max_pv < tolerance:
                if verbose:
                    print("-" * 70)
                    print(f"Converged in {iteration} iterations!")
                break
            
            # Calculate Jacobian and update
            jacobian = self._calculate_jacobian(yields)
            
            try:
                delta_yields = np.linalg.solve(jacobian, pvs)
                yields_prev = yields.copy()
                
                damping = 0.5 if iteration < 3 else 1.0
                yields = yields - damping * delta_yields
                
            except np.linalg.LinAlgError:
                print("WARNING: Singular Jacobian")
                break
        
        # Create final curve
        curve_interp = InterpolatedYieldCurve(
            self.node_times, yields, method=self.interpolation
        )
        final_curve = SOFRCurve(curve_interp)
        
        return final_curve, convergence_info


if __name__ == "__main__":
    from swap_basics import create_annual_leg, create_quarterly_leg
    from io_utils import enable_utf8_stdout

    enable_utf8_stdout()

    print("=" * 80)
    print("SOFR CURVE CONSTRUCTION EXAMPLE")
    print("=" * 80)
    
    # Create synthetic SOFR futures (1M and 3M)
    print("\n1. SOFR FUTURES")
    print("-" * 80)
    
    sofr_futures = [
        # 3-month SOFR futures (quarterly, first 8 contracts)
        SOFRFuture("SR3M1", 0.25, 0.50, 95.00, 3),   # Mar contract: 5.00%
        SOFRFuture("SR3M2", 0.50, 0.75, 95.10, 3),   # Jun: 4.90%
        SOFRFuture("SR3M3", 0.75, 1.00, 95.20, 3),   # Sep: 4.80%
        SOFRFuture("SR3M4", 1.00, 1.25, 95.30, 3),   # Dec: 4.70%
        SOFRFuture("SR3M5", 1.25, 1.50, 95.40, 3),   # Mar+1: 4.60%
        SOFRFuture("SR3M6", 1.50, 1.75, 95.50, 3),   # Jun+1: 4.50%
        SOFRFuture("SR3M7", 1.75, 2.00, 95.55, 3),   # Sep+1: 4.45%
        SOFRFuture("SR3M8", 2.00, 2.25, 95.60, 3),   # Dec+1: 4.40%
    ]
    
    print("SOFR Futures Strip:")
    print(f"{'Contract':<10} {'Period':<20} {'Price':<10} {'Implied Rate'}")
    print("-" * 60)
    for fut in sofr_futures:
        period = f"{fut.t_start:.2f}Y - {fut.t_end:.2f}Y"
        print(f"{fut.contract_code:<10} {period:<20} {fut.price:<10.2f} {fut.implied_rate:>10.3%}")
    
    # Create SOFR swaps
    print("\n2. SOFR SWAPS")
    print("-" * 80)
    
    swap_maturities = [3, 5, 7, 10, 15, 20, 30]
    swap_rates = [0.0430, 0.0420, 0.0415, 0.0410, 0.0405, 0.0402, 0.0400]
    
    sofr_swaps = []
    for maturity, rate in zip(swap_maturities, swap_rates):
        # SOFR swaps typically: annual fixed, quarterly floating
        fixed_leg = create_annual_leg(0, maturity)
        floating_leg = create_quarterly_leg(0, maturity)
        
        swap = SOFRSwap(
            maturity=float(maturity),
            fixed_rate=rate,
            fixed_leg=fixed_leg,
            floating_leg=floating_leg
        )
        sofr_swaps.append(swap)
    
    print("SOFR Swap Rates:")
    print(f"{'Maturity':<10} {'Fixed Rate'}")
    print("-" * 25)
    for mat, rate in zip(swap_maturities, swap_rates):
        print(f"{mat:>8}Y  {rate:>10.3%}")
    
    # Bootstrap the curve
    print("\n3. BOOTSTRAPPING")
    print("-" * 80)
    
    bootstrapper = SOFRCurveBootstrapper(
        sofr_futures=sofr_futures,
        sofr_swaps=sofr_swaps,
        interpolation='cubic'
    )
    
    sofr_curve, info = bootstrapper.bootstrap(verbose=True)
    
    # Verify pricing
    print("\n4. VERIFICATION")
    print("-" * 80)
    print("\nFutures (should be fair value):")
    for fut in sofr_futures[:4]:  # Show first 4
        pv = value_sofr_future(fut, sofr_curve)
        print(f"  {fut.contract_code}: PV = ${pv:>12,.2f}")
    
    print("\nSwaps (should have PV ≈ 0):")
    for swap in sofr_swaps:
        pv = value_sofr_swap(swap, sofr_curve)
        print(f"  {swap.maturity:.0f}Y: PV = {pv:>12.2e}")
    
    # Show curve
    print("\n5. SOFR CURVE ANALYTICS")
    print("-" * 80)
    
    print("\nSOFR Rates:")
    for t in [0.25, 0.5, 1, 2, 5, 10, 30]:
        if t <= sofr_curve.curve.node_times[-1]:
            overnight = sofr_curve.overnight_rate(t)
            print(f"  {t:>5.2f}Y: {overnight:>7.3%}")
    
    print("\nCompounded SOFR (3-month):")
    for t in [0, 0.5, 1, 2, 5]:
        if t + 0.25 <= sofr_curve.curve.node_times[-1]:
            comp = sofr_curve.compounded_rate(t, t + 0.25)
            print(f"  {t:>5.2f}Y × 3M: {comp:>7.3%}")
    
    print("\n" + "=" * 80)
    print("✓ SOFR CURVE SUCCESSFULLY BOOTSTRAPPED!")
    print("=" * 80)
