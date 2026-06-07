# Interest Rate Swap Valuation Framework

Implementation of swap valuation based on OpenGamma's "The Analytic Framework for Implying Yield Curves from Market Data" by Richard White.

## What We've Implemented

### 1. Basic Swap Valuation (`swap_basics.py`)

Implements the fundamental swap equations from Section 1 of the paper:

- **Equation (1)**: PV of fixed leg
  ```
  PV(fixed) = Σ k·αᵢᶠⁱˣ·pᶠᵘⁿᵈ(tᵢᶠⁱˣ)
  ```

- **Equation (2)**: PV of floating leg
  ```
  PV(float) = Σ Fᵢ·αᵢᶠˡᵗ·pᶠᵘⁿᵈ(tᵢᶠˡᵗ)
  ```

- **Equation (3)**: PV of payer swap
  ```
  PV(payer) = PV(float) - PV(fixed)
  ```

- **Equation (4)**: Par swap rate
  ```
  k = Σ(Fᵢ·αᵢᶠˡᵗ·pᶠᵘⁿᵈ(tᵢᶠˡᵗ)) / Σ(αᵢᶠⁱˣ·pᶠᵘⁿᵈ(tᵢᶠⁱˣ))
  ```

**Key Classes:**
- `SwapLeg`: Represents payment schedule (times + accrual fractions)
- `DiscountCurve`: Simple discount factor calculation
- `InterestRateSwap`: Full swap valuation

### 2. Libor-Referenced Swaps (`libor_swaps.py`)

Implements Section 1.1 with Libor reference rates:

- **Equation (5)**: Forward Libor from discount factors
  ```
  Fᵢ = (1/αᶠ)·[p(tᵢ₋₁ˢ)/p(tᵢᵉ) - 1]
  ```

- **Equation (6)**: General par swap rate (multi-curve)
  - Handles separate Libor and funding curves
  - Forward rates from Libor curve
  - Discounting from funding curve

- **Equation (7)**: Simplified formula (when funding = Libor)
  ```
  k = [p(t₀) - p(tₙ)] / Σ(αᵢ·p(tᵢ))
  ```

**Key Classes:**
- `LiborCurve`: Extends DiscountCurve with forward rate calculations
- `LiborSwap`: Swap with Libor reference, supports multi-curve framework

### 3. Comprehensive Tests (`test_swaps.py`)

Demonstrates and validates key concepts:

1. **Par swap has zero PV** - validates equations (3) and (4)
2. **Simplified vs general formula** - verifies equation (7) = equation (6) when funding = Libor
3. **Multi-curve framework** - shows how OIS funding affects par rates
4. **PV sensitivity** - demonstrates how swap value changes with rates
5. **Convexity** - shows non-linear PV response to rate changes

## What We Haven't Implemented Yet

From the paper, we still need to add:

### Section 2: Swap Rate Sensitivities
- Equation (8): Sensitivity ∂k/∂p(t)
- Equations (9-12): Fixed and floating leg sensitivities
- Equation (14): PV sensitivity

### Section 3: Implying Yield Curves
- Newton-Raphson bootstrapping
- Jacobian matrix construction
- Interpolator sensitivity (Section 3.2)

### Section 4: Additional Instruments
- FRAs (Forward Rate Agreements)
- Futures
- Spot Libor / Cash
- FRNs (Floating Rate Notes)
- Basis swaps (tenor swaps and cross-currency swaps)

### Section 5: Hedging
- Delta hedging with curve sensitivity
- Optimal hedge construction

## Usage Examples

### Basic Swap Valuation

```python
from src.swap_basics import *

# Create 5-year swap
fixed_leg = create_annual_leg(0, 5)
floating_leg = create_quarterly_leg(0, 5)

# Discount curve at 3%
curve = DiscountCurve(0.03)

# Assume flat forwards at 3.2%
forward_rates = np.full(len(floating_leg.payment_times), 0.032)

# Calculate par swap rate
par_rate = calculate_par_swap_rate(
    fixed_leg, floating_leg, forward_rates, curve
)

# Create swap at par
swap = InterestRateSwap(
    fixed_leg, floating_leg, par_rate, forward_rates, curve
)

print(f"Par rate: {par_rate:.4%}")
print(f"PV: ${swap.pv_payer_swap():.2f}")  # Should be ~0
```

### Libor-Referenced Swap

```python
from src.libor_swaps import *

# Create curves
libor_curve = LiborCurve(rate=0.04)
ois_curve = DiscountCurve(rate=0.035)  # OIS for funding

# Create swap
fixed_leg = create_annual_leg(0, 5)
floating_leg = create_quarterly_leg(0, 5)

# Calculate par rate with OIS funding
par_rate = calculate_par_swap_rate_libor(
    fixed_leg, floating_leg, libor_curve, ois_curve
)

# Create swap
swap = LiborSwap(
    fixed_leg, floating_leg, par_rate, 
    libor_curve, ois_curve
)

print(f"Par rate: {par_rate:.4%}")
print(f"PV: ${swap.pv_payer_swap():.2f}")
```

### Run Tests

```bash
python test_swaps.py
```

This will:
- Run validation tests
- Demonstrate PV sensitivity
- Generate a PV profile plot

## Key Concepts Demonstrated

### 1. Par Swap
A swap with zero initial PV. The fixed rate that makes this true is the **par swap rate**.

### 2. Multi-Curve Framework
Post-2008, we use separate curves:
- **Libor curve**: For projecting forward rates
- **Funding curve** (e.g., OIS): For discounting cash flows

### 3. Payer vs Receiver
- **Payer swap**: Pay fixed, receive floating (long rates)
- **Receiver swap**: Receive fixed, pay floating (short rates)

### 4. Convexity
Swaps have positive convexity for payer swaps:
- Gains from rate increases > losses from rate decreases

## Next Steps for Learning

To continue building toward curve construction, we should next implement:

1. **Sensitivities (Section 2)**: 
   - Calculate ∂k/∂p(t) for swap rates
   - Calculate ∂PV/∂p(t) for hedging

2. **Simple Bootstrapping**:
   - Start with a single curve
   - Use Newton-Raphson to find curve nodes
   - Implement Jacobian matrix

3. **Interpolation**:
   - Add linear interpolation
   - Add cubic spline interpolation
   - Calculate interpolator sensitivities

4. **Additional Instruments**:
   - Add FRAs for short end
   - Add futures for curve building

Would you like to proceed with any of these?

## References

- OpenGamma: "The Analytic Framework for Implying Yield Curves from Market Data" (March 2012)
- Classic text: *Interest Rate Swaps and Other Derivatives* by Howard Corb
- Classic text: *Fixed Income Securities* by Bruce Tuckman and Angel Serrat
