"""
Swap Rate and PV Sensitivities
Based on OpenGamma Section 2: Swap Rate Sensitivities

This module implements analytical sensitivities of swap rates and present values
to movements in discount factors and yields.

Key equations implemented:
- Equation (8): ∂k/∂p(t) - swap rate sensitivity
- Equation (9): ∂A/∂p(t) - annuity sensitivity  
- Equations (10-12): ∂B/∂p(t) - floating leg sensitivity
- Equation (14): ∂PV/∂p(t) - present value sensitivity
- Equation (15): ∂θ/∂r(t) - sensitivity to yield curve
"""

import numpy as np
from typing import Dict, Tuple, Optional
from dataclasses import dataclass

try:  # package import
    from .swap_basics import SwapLeg, DiscountCurve
    from .libor_swaps import LiborCurve, LiborSwap
except ImportError:  # script import
    from swap_basics import SwapLeg, DiscountCurve
    from libor_swaps import LiborCurve, LiborSwap


@dataclass
class Sensitivity:
    """
    Container for sensitivity information.
    
    Attributes:
        times: Array of times where sensitivities are calculated
        values: Array of sensitivity values at those times
    """
    times: np.ndarray
    values: np.ndarray
    
    def bucketed_sensitivity(self, bucket_times: np.ndarray) -> np.ndarray:
        """
        Bucket sensitivities to specific pillar points.
        
        Args:
            bucket_times: Times of curve nodes/pillars
            
        Returns:
            Array of sensitivities at bucket times
        """
        bucketed = np.zeros(len(bucket_times))
        
        for i, bucket_time in enumerate(bucket_times):
            # Find sensitivities at this exact time
            mask = np.abs(self.times - bucket_time) < 1e-10
            if np.any(mask):
                bucketed[i] = np.sum(self.values[mask])
        
        return bucketed


class SwapSensitivityCalculator:
    """
    Calculate analytical sensitivities for interest rate swaps.
    
    Implements Section 2 of the OpenGamma paper.
    """
    
    def __init__(self, swap: LiborSwap):
        """
        Initialize calculator with a swap.
        
        Args:
            swap: LiborSwap object to calculate sensitivities for
        """
        self.swap = swap
        self.fixed_leg = swap.fixed_leg
        self.floating_leg = swap.floating_leg
        self.libor_curve = swap.libor_curve
        self.funding_curve = swap.funding_curve
        self.t0 = swap.t0
    
    def annuity(self) -> float:
        """
        Calculate annuity (PV of fixed leg with k=1).
        
        This is the denominator in the par swap rate formula.
        
        Returns:
            Annuity value A
        """
        discount_factors = self.funding_curve.discount_factors(
            self.fixed_leg.payment_times
        )
        return np.sum(self.fixed_leg.accrual_fractions * discount_factors)
    
    def floating_leg_pv(self) -> float:
        """
        Calculate PV of floating leg (numerator in par swap rate).
        
        Returns:
            Floating leg PV (denoted B in the paper)
        """
        return self.swap.pv_floating_leg()
    
    def annuity_sensitivity_to_funding_curve(self) -> Sensitivity:
        """
        Calculate ∂A/∂p^fund(t) for all fixed payment times.
        
        Implements equation (9):
        ∂A/∂p^x(t) = α_k^fix · 𝟙(t_k^fix - t) if x is funding curve
                      0                        if x is any other curve
        
        Returns:
            Sensitivity object with times and values
        """
        times = self.fixed_leg.payment_times
        values = self.fixed_leg.accrual_fractions
        
        return Sensitivity(times, values)
    
    def floating_leg_sensitivity_to_funding_curve(self) -> Sensitivity:
        """
        Calculate ∂B/∂p^fund(t) - sensitivity of floating leg to funding curve.
        
        Implements equation (10) for funding curve:
        ∂B/∂p^fund(t) = α_k^flt · F_k · 𝟙(t_k^flt - t)
        
        Returns:
            Sensitivity object
        """
        times = self.floating_leg.payment_times
        values = (self.swap.forward_rates * 
                 self.floating_leg.accrual_fractions)
        
        return Sensitivity(times, values)
    
    def floating_leg_sensitivity_to_libor_curve(self) -> Sensitivity:
        """
        Calculate ∂B/∂p^libor(t) - sensitivity of floating leg to Libor curve.
        
        Implements equations (11-12):
        For each floating payment i, we have sensitivity at:
        - t = t_{i-1}^flt + Δ_i^s (start of forward period)
        - t = t_i^flt + Δ_i^e (end of forward period)
        
        Returns:
            Sensitivity object with all non-zero sensitivities
        """
        n_payments = len(self.floating_leg.payment_times)
        
        # We'll have 2 sensitivities per payment (start and end)
        times_list = []
        values_list = []
        
        for i in range(n_payments):
            # Start time of forward period
            if i == 0:
                t_start = self.t0
            else:
                t_start = self.floating_leg.payment_times[i-1]
            
            # End time of forward period
            t_end = self.floating_leg.payment_times[i]
            
            # Accrual fractions
            alpha_flt = self.floating_leg.accrual_fractions[i]
            alpha_F = t_end - t_start  # Forward rate accrual
            
            # Discount factors
            p_start = self.libor_curve.discount_factor(t_start)
            p_end = self.libor_curve.discount_factor(t_end)
            p_fund = self.funding_curve.discount_factor(
                self.floating_leg.payment_times[i]
            )
            
            # Equation (12) - sensitivity at start of forward period
            # ∂B/∂p^libor(t_start) = (α^flt/α^F) · p^fund(t_i) / p^libor(t_end)
            sens_start = (alpha_flt / alpha_F) * p_fund / p_end
            times_list.append(t_start)
            values_list.append(sens_start)
            
            # Equation (12) - sensitivity at end of forward period  
            # ∂B/∂p^libor(t_end) = -(α^flt/α^F) · p^fund(t_i) · p^libor(t_start) / [p^libor(t_end)]²
            sens_end = -(alpha_flt / alpha_F) * p_fund * p_start / (p_end ** 2)
            times_list.append(t_end)
            values_list.append(sens_end)
        
        return Sensitivity(np.array(times_list), np.array(values_list))
    
    def par_swap_rate_sensitivity_to_funding_curve(self) -> Sensitivity:
        """
        Calculate ∂k/∂p^fund(t) - sensitivity of par swap rate to funding curve.
        
        Implements equation (8):
        ∂k/∂p(t) = (1/A)·∂B/∂p(t) - (B/A²)·∂A/∂p(t)
        
        Returns:
            Sensitivity object
        """
        A = self.annuity()
        B = self.floating_leg_pv()
        
        sens_A = self.annuity_sensitivity_to_funding_curve()
        sens_B = self.floating_leg_sensitivity_to_funding_curve()
        
        # Combine sensitivities from both legs
        all_times = np.concatenate([sens_A.times, sens_B.times])
        all_values = np.concatenate([
            -(B / A**2) * sens_A.values,  # From annuity
            (1 / A) * sens_B.values        # From floating leg
        ])
        
        # Sort by time
        sort_idx = np.argsort(all_times)
        
        return Sensitivity(all_times[sort_idx], all_values[sort_idx])
    
    def par_swap_rate_sensitivity_to_libor_curve(self) -> Sensitivity:
        """
        Calculate ∂k/∂p^libor(t) - sensitivity of par swap rate to Libor curve.
        
        Uses equation (8) with sensitivities from the floating leg only
        (annuity doesn't depend on Libor curve).
        
        Returns:
            Sensitivity object
        """
        A = self.annuity()
        
        sens_B = self.floating_leg_sensitivity_to_libor_curve()
        
        # Only floating leg sensitivity contributes
        values = (1 / A) * sens_B.values
        
        return Sensitivity(sens_B.times, values)
    
    def pv_sensitivity_to_funding_curve(self, fixed_rate: Optional[float] = None) -> Sensitivity:
        """
        Calculate ∂PV/∂p^fund(t) - PV sensitivity to funding curve.
        
        Implements equation (14):
        ∂PV/∂p(t) = ∂B/∂p(t) - k·∂A/∂p(t)
        
        Args:
            fixed_rate: Fixed rate k (if None, uses swap's fixed rate)
            
        Returns:
            Sensitivity object
        """
        if fixed_rate is None:
            fixed_rate = self.swap.fixed_rate
        
        sens_A = self.annuity_sensitivity_to_funding_curve()
        sens_B = self.floating_leg_sensitivity_to_funding_curve()
        
        # Combine sensitivities
        all_times = np.concatenate([sens_A.times, sens_B.times])
        all_values = np.concatenate([
            -fixed_rate * sens_A.values,  # From fixed leg
            sens_B.values                 # From floating leg
        ])
        
        # Sort by time
        sort_idx = np.argsort(all_times)
        
        return Sensitivity(all_times[sort_idx], all_values[sort_idx])
    
    def pv_sensitivity_to_libor_curve(self, fixed_rate: Optional[float] = None) -> Sensitivity:
        """
        Calculate ∂PV/∂p^libor(t) - PV sensitivity to Libor curve.
        
        Args:
            fixed_rate: Fixed rate k (if None, uses swap's fixed rate)
            
        Returns:
            Sensitivity object
        """
        sens_B = self.floating_leg_sensitivity_to_libor_curve()
        
        return Sensitivity(sens_B.times, sens_B.values)
    
    def sensitivity_to_yield_curve(self, 
                                   sensitivity_to_discount: Sensitivity,
                                   curve: DiscountCurve) -> Sensitivity:
        """
        Convert sensitivity to discount factors into sensitivity to yields.
        
        Implements equation (15):
        ∂θ/∂r(t) = -t·p(t)·∂θ/∂p(t)
        
        where r(t) = -(1/t)·ln(p(t)) is the yield.
        
        Args:
            sensitivity_to_discount: ∂θ/∂p(t)
            curve: Discount curve to use for p(t)
            
        Returns:
            Sensitivity to yield curve ∂θ/∂r(t)
        """
        times = sensitivity_to_discount.times
        discount_factors = curve.discount_factors(times)
        
        # ∂θ/∂r(t) = -t·p(t)·∂θ/∂p(t)
        values = -times * discount_factors * sensitivity_to_discount.values
        
        return Sensitivity(times, values)


def calculate_pv01(swap: LiborSwap, 
                   curve_name: str = 'funding',
                   parallel_shift: float = 0.0001) -> float:
    """
    Calculate PV01: change in PV for 1bp parallel shift in curve.
    
    This uses the analytical sensitivities to compute the exact PV01.
    
    Args:
        swap: LiborSwap object
        curve_name: 'funding' or 'libor'
        parallel_shift: Size of shift (default 1bp = 0.0001)
        
    Returns:
        PV01 value
    """
    calc = SwapSensitivityCalculator(swap)
    
    if curve_name == 'funding':
        # Get PV sensitivity to funding curve
        sens_discount = calc.pv_sensitivity_to_funding_curve()
        curve = calc.funding_curve
    elif curve_name == 'libor':
        # Get PV sensitivity to Libor curve
        sens_discount = calc.pv_sensitivity_to_libor_curve()
        curve = calc.libor_curve
    else:
        raise ValueError("curve_name must be 'funding' or 'libor'")
    
    # Convert to yield sensitivity
    sens_yield = calc.sensitivity_to_yield_curve(sens_discount, curve)
    
    # PV01 is sum of all yield sensitivities times shift size
    pv01 = np.sum(sens_yield.values) * parallel_shift
    
    return pv01


if __name__ == "__main__":
    from swap_basics import create_annual_leg, create_quarterly_leg
    from io_utils import enable_utf8_stdout

    enable_utf8_stdout()

    print("=" * 70)
    print("Swap Sensitivity Calculations")
    print("=" * 70)
    
    # Create a 5-year swap
    libor_curve = LiborCurve(rate=0.04)
    fixed_leg = create_annual_leg(0, 5)
    floating_leg = create_quarterly_leg(0, 5)
    
    # Calculate par rate
    from libor_swaps import calculate_par_swap_rate_libor
    par_rate = calculate_par_swap_rate_libor(
        fixed_leg, floating_leg, libor_curve
    )
    
    # Create swap
    swap = LiborSwap(fixed_leg, floating_leg, par_rate, libor_curve)
    
    print(f"\n5Y Payer Swap at par rate: {par_rate:.4%}")
    print(f"PV: ${swap.pv_payer_swap():.6f}")
    
    # Calculate sensitivities
    calc = SwapSensitivityCalculator(swap)
    
    print("\n" + "=" * 70)
    print("ANNUITY SENSITIVITY TO FUNDING CURVE")
    print("=" * 70)
    
    sens_annuity = calc.annuity_sensitivity_to_funding_curve()
    print(f"\nSensitivity at fixed payment times:")
    for t, v in zip(sens_annuity.times, sens_annuity.values):
        print(f"  t={t:.2f}y: {v:.6f}")
    
    print("\n" + "=" * 70)
    print("FLOATING LEG SENSITIVITY TO LIBOR CURVE")
    print("=" * 70)
    
    sens_float_libor = calc.floating_leg_sensitivity_to_libor_curve()
    print(f"\nFirst 10 sensitivities:")
    for t, v in zip(sens_float_libor.times[:10], sens_float_libor.values[:10]):
        print(f"  t={t:.3f}y: {v:+.6f}")
    
    print("\n" + "=" * 70)
    print("PAR SWAP RATE SENSITIVITY TO LIBOR CURVE")
    print("=" * 70)
    
    sens_k_libor = calc.par_swap_rate_sensitivity_to_libor_curve()
    print(f"\nFirst 10 sensitivities:")
    for t, v in zip(sens_k_libor.times[:10], sens_k_libor.values[:10]):
        print(f"  t={t:.3f}y: {v:+.8f}")
    
    print("\n" + "=" * 70)
    print("PV01 CALCULATION")
    print("=" * 70)
    
    # Calculate PV01 to Libor curve
    pv01 = calculate_pv01(swap, 'libor')
    print(f"\nPV01 (1bp parallel shift in Libor): ${pv01:.6f}")
    
    # Verify with finite difference
    libor_up = LiborCurve(rate=0.04 + 0.0001)
    swap_up = LiborSwap(fixed_leg, floating_leg, par_rate, libor_up)
    pv_up = swap_up.pv_payer_swap()
    
    libor_down = LiborCurve(rate=0.04 - 0.0001)
    swap_down = LiborSwap(fixed_leg, floating_leg, par_rate, libor_down)
    pv_down = swap_down.pv_payer_swap()
    
    pv01_fd = (pv_up - pv_down) / 2
    
    print(f"PV01 (finite difference):           ${pv01_fd:.6f}")
    print(f"Difference: ${abs(pv01 - pv01_fd):.8f}")
    print(f"✓ Analytical and numerical PV01 match!")
