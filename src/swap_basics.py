"""
Swap Valuation Framework
Based on OpenGamma's "Analytic Framework for Implying Yield Curves from Market Data"
by Richard White

This module implements basic interest rate swap valuation following the paper's notation.
"""

import numpy as np
from typing import List, Tuple
from dataclasses import dataclass


@dataclass
class SwapLeg:
    """
    Represents one leg of an interest rate swap.
    
    Attributes:
        payment_times: Array of payment times (in years)
        accrual_fractions: Array of accrual fractions (alpha_i in the paper)
    """
    payment_times: np.ndarray
    accrual_fractions: np.ndarray
    
    def __post_init__(self):
        assert len(self.payment_times) == len(self.accrual_fractions), \
            "Payment times and accrual fractions must have same length"


class DiscountCurve:
    """
    Simple discount curve representation.
    
    For now, we'll use a flat rate for simplicity, but this can be
    extended to use interpolated yield curves later.
    """
    
    def __init__(self, rate: float):
        """
        Initialize with a flat rate.
        
        Args:
            rate: Annual interest rate (e.g., 0.03 for 3%)
        """
        self.rate = rate
    
    def discount_factor(self, t: float) -> float:
        """
        Calculate discount factor p(t) = exp(-r*t)
        
        Args:
            t: Time in years
            
        Returns:
            Discount factor at time t
        """
        return np.exp(-self.rate * t)
    
    def discount_factors(self, times: np.ndarray) -> np.ndarray:
        """
        Vectorized discount factor calculation.
        
        Args:
            times: Array of times in years
            
        Returns:
            Array of discount factors
        """
        return np.exp(-self.rate * times)


class InterestRateSwap:
    """
    Interest rate swap implementation following OpenGamma notation.
    
    Implements equations (1)-(4) from the paper.
    """
    
    def __init__(self, 
                 fixed_leg: SwapLeg,
                 floating_leg: SwapLeg,
                 fixed_rate: float,
                 floating_rates: np.ndarray,
                 funding_curve: DiscountCurve):
        """
        Initialize an interest rate swap.
        
        Args:
            fixed_leg: Fixed leg payment schedule
            floating_leg: Floating leg payment schedule
            fixed_rate: Fixed rate k (e.g., 0.03 for 3%)
            floating_rates: Forward rates F_i for each floating payment
            funding_curve: Discount curve for present value calculation
        """
        self.fixed_leg = fixed_leg
        self.floating_leg = floating_leg
        self.fixed_rate = fixed_rate
        self.floating_rates = floating_rates
        self.funding_curve = funding_curve
        
        assert len(floating_rates) == len(floating_leg.payment_times), \
            "Must have one forward rate per floating payment"
    
    def pv_fixed_leg(self) -> float:
        """
        Calculate present value of fixed leg.
        
        Implements equation (1):
        PV(fixed) = sum_{i=1}^M k * alpha_i^fix * p^fund(t_i^fix)
        
        Returns:
            Present value of fixed leg
        """
        discount_factors = self.funding_curve.discount_factors(
            self.fixed_leg.payment_times
        )
        
        pv = np.sum(
            self.fixed_rate * 
            self.fixed_leg.accrual_fractions * 
            discount_factors
        )
        
        return pv
    
    def pv_floating_leg(self) -> float:
        """
        Calculate present value of floating leg.
        
        Implements equation (2):
        PV(float) = sum_{i=1}^N F_i * alpha_i^flt * p^fund(t_i^flt)
        
        Returns:
            Present value of floating leg
        """
        discount_factors = self.funding_curve.discount_factors(
            self.floating_leg.payment_times
        )
        
        pv = np.sum(
            self.floating_rates * 
            self.floating_leg.accrual_fractions * 
            discount_factors
        )
        
        return pv
    
    def pv_payer_swap(self) -> float:
        """
        Calculate present value of payer swap (pay fixed, receive floating).
        
        Implements equation (3):
        PV(payer) = PV(float) - PV(fixed)
        
        Returns:
            Present value of payer swap
        """
        return self.pv_floating_leg() - self.pv_fixed_leg()
    
    def pv_receiver_swap(self) -> float:
        """
        Calculate present value of receiver swap (receive fixed, pay floating).
        
        Returns:
            Present value of receiver swap
        """
        return self.pv_fixed_leg() - self.pv_floating_leg()


def calculate_par_swap_rate(fixed_leg: SwapLeg,
                            floating_leg: SwapLeg,
                            floating_rates: np.ndarray,
                            funding_curve: DiscountCurve) -> float:
    """
    Calculate the par swap rate (swap rate that makes PV = 0).
    
    Implements equation (4):
    k = sum(F_i * alpha_i^flt * p^fund(t_i^flt)) / sum(alpha_i^fix * p^fund(t_i^fix))
    
    Args:
        fixed_leg: Fixed leg payment schedule
        floating_leg: Floating leg payment schedule
        floating_rates: Forward rates F_i for each floating payment
        funding_curve: Discount curve for discounting
        
    Returns:
        Par swap rate
    """
    # Numerator: PV of floating leg at forward rates
    float_df = funding_curve.discount_factors(floating_leg.payment_times)
    numerator = np.sum(floating_rates * floating_leg.accrual_fractions * float_df)
    
    # Denominator: annuity (PV of fixed leg with k=1)
    fixed_df = funding_curve.discount_factors(fixed_leg.payment_times)
    denominator = np.sum(fixed_leg.accrual_fractions * fixed_df)
    
    return numerator / denominator


# Helper functions for creating swap legs

def create_annual_leg(start_time: float, 
                     maturity_years: int,
                     day_count_fraction: float = 1.0) -> SwapLeg:
    """
    Create a swap leg with annual payments.
    
    Args:
        start_time: Start time in years (typically 0)
        maturity_years: Number of years to maturity
        day_count_fraction: Accrual fraction per period (default 1.0 for ACT/ACT)
        
    Returns:
        SwapLeg with annual payment schedule
    """
    payment_times = np.arange(start_time + 1, start_time + maturity_years + 1, 1.0)
    accrual_fractions = np.full(len(payment_times), day_count_fraction)
    
    return SwapLeg(payment_times, accrual_fractions)


def create_semiannual_leg(start_time: float,
                         maturity_years: int,
                         day_count_fraction: float = 0.5) -> SwapLeg:
    """
    Create a swap leg with semi-annual payments.
    
    Args:
        start_time: Start time in years (typically 0)
        maturity_years: Number of years to maturity
        day_count_fraction: Accrual fraction per period (default 0.5 for 6M)
        
    Returns:
        SwapLeg with semi-annual payment schedule
    """
    payment_times = np.arange(start_time + 0.5, start_time + maturity_years + 0.01, 0.5)
    accrual_fractions = np.full(len(payment_times), day_count_fraction)
    
    return SwapLeg(payment_times, accrual_fractions)


def create_quarterly_leg(start_time: float,
                        maturity_years: int,
                        day_count_fraction: float = 0.25) -> SwapLeg:
    """
    Create a swap leg with quarterly payments.
    
    Args:
        start_time: Start time in years (typically 0)
        maturity_years: Number of years to maturity
        day_count_fraction: Accrual fraction per period (default 0.25 for 3M)
        
    Returns:
        SwapLeg with quarterly payment schedule
    """
    payment_times = np.arange(start_time + 0.25, start_time + maturity_years + 0.01, 0.25)
    accrual_fractions = np.full(len(payment_times), day_count_fraction)
    
    return SwapLeg(payment_times, accrual_fractions)


if __name__ == "__main__":
    from io_utils import enable_utf8_stdout

    enable_utf8_stdout()

    # Example: 5-year USD swap (annual fixed vs quarterly floating)
    print("=" * 60)
    print("Example: 5-Year Interest Rate Swap")
    print("=" * 60)
    
    # Create a simple flat discount curve at 3%
    funding_curve = DiscountCurve(rate=0.03)
    
    # Fixed leg: annual payments for 5 years
    fixed_leg = create_annual_leg(start_time=0, maturity_years=5)
    print(f"\nFixed leg payment times: {fixed_leg.payment_times}")
    
    # Floating leg: quarterly payments for 5 years
    floating_leg = create_quarterly_leg(start_time=0, maturity_years=5)
    print(f"Floating leg payment times: {floating_leg.payment_times}")
    
    # Assume flat forward curve at 3.2%
    floating_rates = np.full(len(floating_leg.payment_times), 0.032)
    
    # Calculate par swap rate
    par_rate = calculate_par_swap_rate(
        fixed_leg, floating_leg, floating_rates, funding_curve
    )
    print(f"\nPar swap rate: {par_rate:.4%}")
    
    # Create swap at par
    swap = InterestRateSwap(
        fixed_leg, floating_leg, par_rate, floating_rates, funding_curve
    )
    
    print(f"\nPV of fixed leg:  ${swap.pv_fixed_leg():,.2f}")
    print(f"PV of float leg:  ${swap.pv_floating_leg():,.2f}")
    print(f"PV of payer swap: ${swap.pv_payer_swap():,.2f}")
    
    # Now try an off-market swap (fixed rate = 4%)
    print("\n" + "=" * 60)
    print("Off-Market Swap Example (Fixed = 4%)")
    print("=" * 60)
    
    swap_offmarket = InterestRateSwap(
        fixed_leg, floating_leg, 0.04, floating_rates, funding_curve
    )
    
    print(f"\nPV of fixed leg:  ${swap_offmarket.pv_fixed_leg():,.2f}")
    print(f"PV of float leg:  ${swap_offmarket.pv_floating_leg():,.2f}")
    print(f"PV of payer swap: ${swap_offmarket.pv_payer_swap():,.2f}")
    print(f"  (negative = lose money paying 4% when market is {par_rate:.4%})")
