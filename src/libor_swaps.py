"""
Libor-Referenced Swaps
Based on OpenGamma Section 1.1

This implements swaps where the floating rate is Libor, with forward rates
derived from discount curves (equation 5-7).
"""

import numpy as np
from typing import Optional
from dataclasses import dataclass

try:  # package import (e.g. ``from src import ...``)
    from .swap_basics import SwapLeg, DiscountCurve
except ImportError:  # script import (e.g. ``python src/libor_swaps.py``)
    from swap_basics import SwapLeg, DiscountCurve


class LiborCurve(DiscountCurve):
    """
    Libor discount curve with forward rate calculations.
    
    Implements equation (5) for forward Libor rates.
    """
    
    def forward_rate(self, 
                     t_start: float, 
                     t_end: float,
                     delta_s: float = 0.0,
                     delta_e: float = 0.0) -> float:
        """
        Calculate forward Libor rate between two times.
        
        Implements equation (5):
        F_i = (1/alpha_F) * [p(t_start + delta_s) / p(t_end + delta_e) - 1]
        
        Args:
            t_start: Start time of forward period
            t_end: End time of forward period
            delta_s: Adjustment to start time (typically 0)
            delta_e: Adjustment to end time (typically 0)
            
        Returns:
            Forward Libor rate for the period
        """
        alpha_F = t_end - t_start  # Accrual fraction for reference rate
        
        p_start = self.discount_factor(t_start + delta_s)
        p_end = self.discount_factor(t_end + delta_e)
        
        forward_rate = (1.0 / alpha_F) * (p_start / p_end - 1.0)
        
        return forward_rate
    
    def forward_rates_for_schedule(self,
                                   payment_times: np.ndarray,
                                   t0: float = 0.0) -> np.ndarray:
        """
        Calculate forward rates for a payment schedule.
        
        Args:
            payment_times: Array of floating payment times
            t0: Start time (effective date) of the swap
            
        Returns:
            Array of forward rates, one per payment period
        """
        n_payments = len(payment_times)
        forward_rates = np.zeros(n_payments)
        
        for i in range(n_payments):
            if i == 0:
                t_start = t0
            else:
                t_start = payment_times[i-1]
            
            t_end = payment_times[i]
            
            forward_rates[i] = self.forward_rate(t_start, t_end)
        
        return forward_rates


class LiborSwap:
    """
    Interest rate swap with Libor reference rate.
    
    This is the most common type of interest rate swap. The floating
    leg references Libor, and forward rates are implied from the
    discount curves.
    """
    
    def __init__(self,
                 fixed_leg: SwapLeg,
                 floating_leg: SwapLeg,
                 fixed_rate: float,
                 libor_curve: LiborCurve,
                 funding_curve: Optional[DiscountCurve] = None,
                 t0: float = 0.0):
        """
        Initialize a Libor-referenced swap.
        
        Args:
            fixed_leg: Fixed leg payment schedule
            floating_leg: Floating leg payment schedule  
            fixed_rate: Fixed rate k
            libor_curve: Libor discount curve
            funding_curve: Funding discount curve (if None, assumes funding at Libor)
            t0: Effective date of swap
        """
        self.fixed_leg = fixed_leg
        self.floating_leg = floating_leg
        self.fixed_rate = fixed_rate
        self.libor_curve = libor_curve
        self.funding_curve = funding_curve if funding_curve is not None else libor_curve
        self.t0 = t0
        
        # Calculate forward rates from Libor curve
        self.forward_rates = libor_curve.forward_rates_for_schedule(
            floating_leg.payment_times, t0
        )
    
    def pv_fixed_leg(self) -> float:
        """PV of fixed leg using funding curve."""
        discount_factors = self.funding_curve.discount_factors(
            self.fixed_leg.payment_times
        )
        
        return np.sum(
            self.fixed_rate * 
            self.fixed_leg.accrual_fractions * 
            discount_factors
        )
    
    def pv_floating_leg(self) -> float:
        """
        PV of floating leg.
        
        Uses forward rates from Libor curve and discounting from funding curve.
        """
        discount_factors = self.funding_curve.discount_factors(
            self.floating_leg.payment_times
        )
        
        return np.sum(
            self.forward_rates * 
            self.floating_leg.accrual_fractions * 
            discount_factors
        )
    
    def pv_payer_swap(self) -> float:
        """PV of payer swap (pay fixed, receive floating)."""
        return self.pv_floating_leg() - self.pv_fixed_leg()
    
    def pv_receiver_swap(self) -> float:
        """PV of receiver swap (receive fixed, pay floating)."""
        return self.pv_fixed_leg() - self.pv_floating_leg()
    
    def simplified_pv_payer_swap(self) -> float:
        """
        Simplified PV formula when funding is at Libor and deltas are zero.
        
        Implements equation (7):
        PV = p(t0) - p(tN) - k * sum(alpha_i * p(t_i))
        
        This only works when funding_curve == libor_curve.
        """
        if self.funding_curve != self.libor_curve:
            raise ValueError("Simplified formula only works when funding is at Libor")
        
        p_start = self.libor_curve.discount_factor(self.t0)
        p_end = self.libor_curve.discount_factor(self.floating_leg.payment_times[-1])
        
        discount_factors = self.libor_curve.discount_factors(
            self.fixed_leg.payment_times
        )
        annuity = np.sum(self.fixed_leg.accrual_fractions * discount_factors)
        
        return p_start - p_end - self.fixed_rate * annuity


def calculate_par_swap_rate_libor(fixed_leg: SwapLeg,
                                   floating_leg: SwapLeg,
                                   libor_curve: LiborCurve,
                                   funding_curve: Optional[DiscountCurve] = None,
                                   t0: float = 0.0) -> float:
    """
    Calculate par swap rate for a Libor-referenced swap.
    
    Implements equation (6) or (7) depending on whether funding is at Libor.
    
    Args:
        fixed_leg: Fixed leg payment schedule
        floating_leg: Floating leg payment schedule
        libor_curve: Libor discount curve
        funding_curve: Funding curve (if None, assumes funding at Libor)
        t0: Effective date
        
    Returns:
        Par swap rate
    """
    if funding_curve is None:
        funding_curve = libor_curve
    
    # Calculate forward rates
    forward_rates = libor_curve.forward_rates_for_schedule(
        floating_leg.payment_times, t0
    )
    
    # Numerator: PV of floating leg at forward rates
    float_df = funding_curve.discount_factors(floating_leg.payment_times)
    numerator = np.sum(forward_rates * floating_leg.accrual_fractions * float_df)
    
    # Denominator: annuity
    fixed_df = funding_curve.discount_factors(fixed_leg.payment_times)
    denominator = np.sum(fixed_leg.accrual_fractions * fixed_df)
    
    return numerator / denominator


def calculate_par_swap_rate_libor_simplified(fixed_leg: SwapLeg,
                                             floating_leg: SwapLeg,
                                             libor_curve: LiborCurve,
                                             t0: float = 0.0) -> float:
    """
    Simplified par swap rate when funding is at Libor.
    
    Implements equation (7):
    k = [p(t0) - p(tN)] / sum(alpha_i * p(t_i))
    
    This is the "textbook" formula.
    """
    p_start = libor_curve.discount_factor(t0)
    p_end = libor_curve.discount_factor(floating_leg.payment_times[-1])
    
    discount_factors = libor_curve.discount_factors(fixed_leg.payment_times)
    annuity = np.sum(fixed_leg.accrual_fractions * discount_factors)
    
    return (p_start - p_end) / annuity


if __name__ == "__main__":
    from swap_basics import create_annual_leg, create_quarterly_leg
    from io_utils import enable_utf8_stdout

    enable_utf8_stdout()

    print("=" * 70)
    print("Example: 5-Year USD Libor Swap")
    print("=" * 70)
    
    # Create Libor curve at 3.5%
    libor_curve = LiborCurve(rate=0.035)
    
    # Create swap legs
    fixed_leg = create_annual_leg(start_time=0, maturity_years=5)
    floating_leg = create_quarterly_leg(start_time=0, maturity_years=5)
    
    print(f"\nLibor curve rate: 3.5%")
    print(f"Fixed leg: {len(fixed_leg.payment_times)} annual payments")
    print(f"Float leg: {len(floating_leg.payment_times)} quarterly payments")
    
    # Calculate forward rates
    forward_rates = libor_curve.forward_rates_for_schedule(floating_leg.payment_times)
    print(f"\nForward 3M Libor rates (first 5): {forward_rates[:5] * 100}")
    print(f"  (all rates are approximately 3.5% since we have a flat curve)")
    
    # Calculate par swap rate (funding at Libor)
    par_rate = calculate_par_swap_rate_libor_simplified(
        fixed_leg, floating_leg, libor_curve
    )
    print(f"\nPar swap rate (simplified formula): {par_rate:.4%}")
    
    # Verify with general formula
    par_rate_general = calculate_par_swap_rate_libor(
        fixed_leg, floating_leg, libor_curve, funding_curve=libor_curve
    )
    print(f"Par swap rate (general formula):    {par_rate_general:.4%}")
    print(f"  (both formulas give same answer when funding = Libor)")
    
    # Create swap at par
    swap = LiborSwap(fixed_leg, floating_leg, par_rate, libor_curve)
    
    print(f"\n--- At-Par Swap Valuation ---")
    print(f"PV of fixed leg:  ${swap.pv_fixed_leg():.6f}")
    print(f"PV of float leg:  ${swap.pv_floating_leg():.6f}")
    print(f"PV of payer swap: ${swap.pv_payer_swap():.6f}")
    print(f"  (should be ~0 for par swap)")
    
    # Verify simplified formula
    pv_simplified = swap.simplified_pv_payer_swap()
    print(f"\nPV using simplified formula (eq 7): ${pv_simplified:.6f}")
    
    # Now with different funding curve (e.g., OIS at 3%)
    print("\n" + "=" * 70)
    print("Example: Same swap but with OIS funding at 3%")
    print("=" * 70)
    
    funding_curve = DiscountCurve(rate=0.03)  # OIS lower than Libor
    
    par_rate_ois = calculate_par_swap_rate_libor(
        fixed_leg, floating_leg, libor_curve, funding_curve
    )
    print(f"\nPar swap rate with OIS funding: {par_rate_ois:.4%}")
    print(f"  (differs from Libor-funded: lower discounting reweights the legs)")
    
    swap_ois = LiborSwap(fixed_leg, floating_leg, par_rate_ois, 
                         libor_curve, funding_curve)
    
    print(f"\nPV of fixed leg:  ${swap_ois.pv_fixed_leg():.6f}")
    print(f"PV of float leg:  ${swap_ois.pv_floating_leg():.6f}")
    print(f"PV of payer swap: ${swap_ois.pv_payer_swap():.6f}")
