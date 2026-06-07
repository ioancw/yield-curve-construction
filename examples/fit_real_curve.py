"""
Fit a real-rate swap curve three ways and compare the differences
=================================================================

End-to-end walkthrough:

1. Take a snapshot of USD SOFR par swap rates (illustrative recent levels -
   edit ``MARKET`` below to drop in your own Bloomberg/Refinitiv quotes).
2. Bootstrap a zero curve with three interpolation schemes: linear,
   cubic spline, and natural cubic spline.
3. Verify the fit (every input swap should reprice to PV approximately 0).
4. Plot zero yields, instantaneous forwards, and the method-to-method
   differences - the forward rate panel is where the interpolation choice
   really shows up.

Run from the repo root:  ``python examples/fit_real_curve.py``
"""

import argparse
import os
import sys

import numpy as np
import matplotlib.pyplot as plt

# Make the `src` package and sibling example modules importable.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.swap_basics import create_annual_leg, create_quarterly_leg
from src.io_utils import enable_utf8_stdout, output_path
from src.market_data import load_swaps
from cubic_bootstrap import MarketSwap, bootstrap_curve_spline, evaluate_swap_pv


# ----------------------------------------------------------------------------
# 1. Market data: USD SOFR par swap rates (illustrative snapshot).
#    Annual fixed vs quarterly SOFR, par (PV = 0) quotes.
#    Replace these with live quotes whenever you like.
# ----------------------------------------------------------------------------
MARKET = {
    #  tenor (yrs):  par swap rate
    1:  0.0420,
    2:  0.0395,
    3:  0.0385,
    5:  0.0380,
    7:  0.0382,
    10: 0.0388,
    15: 0.0395,
    20: 0.0398,
    30: 0.0395,
}

METHODS = ["linear", "cubic", "natural"]
COLORS = {"linear": "#1f77b4", "cubic": "#d62728", "natural": "#2ca02c"}


def build_market_swaps(market):
    """Turn {tenor: rate} into MarketSwap objects (annual fixed / quarterly float)."""
    swaps = []
    for tenor, rate in sorted(market.items()):
        fixed_leg = create_annual_leg(0, int(tenor))
        floating_leg = create_quarterly_leg(0, int(tenor))
        swaps.append(MarketSwap(float(tenor), rate, fixed_leg, floating_leg))
    return swaps


def fit_all_methods(swaps):
    """Bootstrap one curve per interpolation method."""
    curves = {}
    for method in METHODS:
        curve, info = bootstrap_curve_spline(swaps, method=method, verbose=False)
        curves[method] = curve
        max_pv = info["max_pv"][-1]
        n_iter = info["iterations"][-1]
        print(f"  {method:<8} converged in {n_iter:2d} iters, "
              f"max |reprice PV| = {max_pv:.2e}")
    return curves


def reprice_check(swaps, curves):
    """Confirm each input swap reprices to ~0 on every fitted curve."""
    print("\nRepricing check (PV per $1 notional, should be ~0):")
    header = "  Tenor   " + "".join(f"{m:>14}" for m in METHODS)
    print(header)
    for swap in swaps:
        row = f"  {swap.maturity:>4.0f}Y  "
        for method in METHODS:
            pv = evaluate_swap_pv(swap, curves[method])
            row += f"{pv:>14.2e}"
        print(row)


def difference_table(curves):
    """Show zero yields at *interpolated* tenors where method choice matters."""
    probe = [4.0, 6.0, 8.0, 9.0, 12.0, 25.0]  # points between the market nodes
    print("\nZero yields at interpolated tenors (bps difference vs linear):")
    print(f"  {'Tenor':<8}{'linear':>10}{'cubic':>10}{'natural':>10}"
          f"{'cub-lin':>10}{'nat-lin':>10}")
    for t in probe:
        y = {m: curves[m].yield_at_time(t) for m in METHODS}
        cub_lin = (y["cubic"] - y["linear"]) * 1e4
        nat_lin = (y["natural"] - y["linear"]) * 1e4
        print(f"  {t:<8.0f}{y['linear']:>9.3%}{y['cubic']:>10.3%}"
              f"{y['natural']:>10.3%}{cub_lin:>9.1f}{nat_lin:>9.1f}")


def plot_curves(swaps, curves, filename="fit_real_curve.png"):
    """Four panels: yields, forwards, and the differences vs linear."""
    node_t = np.array([s.maturity for s in swaps])
    node_r = np.array([s.rate for s in swaps])

    t = np.linspace(node_t[0], node_t[-1], 600)
    t_fwd = t[1:]  # instantaneous forward undefined at the very first point

    yields = {m: np.array([curves[m].yield_at_time(x) for x in t]) for m in METHODS}
    fwds = {m: np.array([curves[m].instantaneous_forward_rate(x) for x in t_fwd])
            for m in METHODS}

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    # Panel 1: fitted zero yields + market quotes
    ax = axes[0, 0]
    for m in METHODS:
        ax.plot(t, yields[m] * 100, color=COLORS[m], lw=2, label=m, alpha=0.85)
    ax.plot(node_t, node_r * 100, "ko", ms=7, label="Par swap quotes")
    ax.set(xlabel="Maturity (years)", ylabel="Zero yield (%)",
           title="Fitted SOFR zero curve")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 2: instantaneous forwards (where the methods diverge most)
    ax = axes[0, 1]
    for m in METHODS:
        ax.plot(t_fwd, fwds[m] * 100, color=COLORS[m], lw=2, label=m, alpha=0.85)
    for nt in node_t:
        ax.axvline(nt, color="gray", ls="--", alpha=0.25)
    ax.set(xlabel="Maturity (years)", ylabel="Instantaneous forward (%)",
           title="Forward rates  (linear = kinks, cubic = smooth/overshoot)")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 3: yield difference vs linear
    ax = axes[1, 0]
    for m in ("cubic", "natural"):
        ax.plot(t, (yields[m] - yields["linear"]) * 1e4, color=COLORS[m], lw=2,
                label=f"{m} - linear")
    ax.axhline(0, color="k", alpha=0.3)
    for nt in node_t:
        ax.axvline(nt, color="gray", ls="--", alpha=0.2)
    ax.set(xlabel="Maturity (years)", ylabel="Yield difference (bps)",
           title="Zero-yield difference vs linear")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 4: forward difference vs linear
    ax = axes[1, 1]
    for m in ("cubic", "natural"):
        ax.plot(t_fwd, (fwds[m] - fwds["linear"]) * 1e4, color=COLORS[m], lw=2,
                label=f"{m} - linear")
    ax.axhline(0, color="k", alpha=0.3)
    for nt in node_t:
        ax.axvline(nt, color="gray", ls="--", alpha=0.2)
    ax.set(xlabel="Maturity (years)", ylabel="Forward difference (bps)",
           title="Forward-rate difference vs linear")
    ax.grid(alpha=0.3); ax.legend()

    fig.tight_layout()
    path = output_path(filename)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    return path


def parse_args():
    p = argparse.ArgumentParser(description="Fit a SOFR par-swap curve three ways.")
    p.add_argument("csv", nargs="?",
                   help="CSV with columns tenor,rate (default: built-in sample)")
    p.add_argument("--decimal", action="store_true",
                   help="treat CSV rates as decimals (0.042) rather than percent (4.2)")
    return p.parse_args()


def main(args=None):
    enable_utf8_stdout()

    if args and args.csv:
        market = load_swaps(args.csv, percent=not args.decimal)
        source = args.csv
    else:
        market = MARKET
        source = "built-in sample"

    print("=" * 70)
    print("FITTING A USD SOFR SWAP CURVE FROM PAR RATES")
    print("=" * 70)

    print(f"\nMarket par swap rates (source: {source}):")
    for tenor, rate in sorted(market.items()):
        print(f"  {tenor:>4g}Y : {rate:.3%}")

    swaps = build_market_swaps(market)

    print("\nBootstrapping:")
    curves = fit_all_methods(swaps)

    reprice_check(swaps, curves)
    difference_table(curves)

    path = plot_curves(swaps, curves)
    print(f"\nPlot saved to: {path}")
    print("\nTakeaway: yields agree closely between methods, but the implied")
    print("forward curve is where linear (kinked) and cubic (smooth, can")
    print("overshoot) visibly diverge - that is what matters for pricing")
    print("anything forward-looking (options, FRAs, carry/roll).")


if __name__ == "__main__":
    main(parse_args())
