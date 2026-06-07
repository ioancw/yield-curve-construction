"""
Bootstrap a single SOFR curve from the futures strip + swaps
============================================================

This builds ONE SOFR curve across the whole maturity span:

  * SHORT END  -> CME 3M SOFR futures (quarterly, ~0-2Y)
  * LONG END   -> SOFR par swaps (3Y-30Y)

It fits the curve TWO ways - linear and cubic on zero yields - and compares
them against the discrete futures strip. The headline lesson: a naive cubic
spline through a dense futures strip + sparse swap grid OVERSHOOTS at the
handover and throws off the implied forwards, while linear stays well-behaved.
That instability is exactly why the short end is usually built on forward
rates / meeting dates instead (see fit_meeting_date_curve.py).

Edit FUTURES and SWAPS below to drop in your own quotes.
Run from the repo root:  ``python examples/fit_sofr_futures_swaps.py``
"""

import argparse
import os
import sys

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.swap_basics import create_annual_leg, create_quarterly_leg
from src.sofr_curves import (
    SOFRFuture, SOFRSwap, SOFRCurveBootstrapper,
    value_sofr_future, value_sofr_swap,
)
from src.io_utils import enable_utf8_stdout, output_path
from src.market_data import load_futures, load_swaps


# ----------------------------------------------------------------------------
# 1. Market data (illustrative). Futures price = 100 - implied 3M rate.
#    Each tuple: (code, t_start, t_end, price). 3M contracts, quarterly.
# ----------------------------------------------------------------------------
FUTURES = [
    ("SR3-1", 0.25, 0.50, 95.70),   # 4.30%
    ("SR3-2", 0.50, 0.75, 95.90),   # 4.10%
    ("SR3-3", 0.75, 1.00, 96.10),   # 3.90%
    ("SR3-4", 1.00, 1.25, 96.25),   # 3.75%
    ("SR3-5", 1.25, 1.50, 96.35),   # 3.65%
    ("SR3-6", 1.50, 1.75, 96.40),   # 3.60%
    ("SR3-7", 1.75, 2.00, 96.42),   # 3.58%
    ("SR3-8", 2.00, 2.25, 96.43),   # 3.57%
]

# Par SOFR swap rates (annual fixed vs quarterly compounded SOFR).
SWAPS = {
    3:  0.0360,
    5:  0.0370,
    7:  0.0380,
    10: 0.0388,
    15: 0.0395,
    20: 0.0398,
    30: 0.0395,
}


def build_instruments(futures_rows, swaps_map):
    futures = [SOFRFuture(code, t0, t1, price, 3) for code, t0, t1, price in futures_rows]
    swaps = [
        SOFRSwap(float(m), r, create_annual_leg(0, int(m)), create_quarterly_leg(0, int(m)))
        for m, r in sorted(swaps_map.items())
    ]
    return futures, swaps


def parse_args():
    p = argparse.ArgumentParser(
        description="Bootstrap one SOFR curve from a futures strip + swaps.")
    p.add_argument("futures_csv", nargs="?",
                   help="CSV with columns code,t_start,t_end,price")
    p.add_argument("swaps_csv", nargs="?",
                   help="CSV with columns tenor,rate")
    p.add_argument("--decimal", action="store_true",
                   help="treat CSV swap rates as decimals rather than percent")
    return p.parse_args()


def main(args=None):
    enable_utf8_stdout()

    futures_rows = load_futures(args.futures_csv) if (args and args.futures_csv) else FUTURES
    swaps_map = (load_swaps(args.swaps_csv, percent=not args.decimal)
                 if (args and args.swaps_csv) else SWAPS)
    fut_src = args.futures_csv if (args and args.futures_csv) else "built-in sample"
    swp_src = args.swaps_csv if (args and args.swaps_csv) else "built-in sample"

    print("=" * 70)
    print("BOOTSTRAPPING A SOFR CURVE FROM FUTURES + SWAPS")
    print("=" * 70)
    print(f"futures source: {fut_src}")
    print(f"swaps source:   {swp_src}")

    futures, swaps = build_instruments(futures_rows, swaps_map)

    print("\n3M SOFR futures strip:")
    for f in futures:
        print(f"  {f.contract_code:<7} {f.t_start:.2f}-{f.t_end:.2f}Y  "
              f"price {f.price:.2f}  implied {f.implied_rate:.3%}")
    print("\nSOFR par swaps:")
    for m, r in sorted(SWAPS.items()):
        print(f"  {m:>3}Y : {r:.3%}")

    # ------------------------------------------------------------------
    # 2. Bootstrap the SAME instruments two ways.
    # ------------------------------------------------------------------
    methods = ["linear", "cubic"]
    colors = {"linear": "C0", "cubic": "C3"}
    curves = {}
    print("\nBootstrapping (single SOFR curve, two interpolations):")
    for method in methods:
        c, info = SOFRCurveBootstrapper(futures, swaps, interpolation=method).bootstrap(verbose=False)
        curves[method] = c
        print(f"  {method:<7} converged in {info['iterations'][-1]:2d} iters, "
              f"max |PV| = {info['max_pv'][-1]:.2e}")

    # ------------------------------------------------------------------
    # 3. Reprice the inputs (both methods fit the nodes exactly).
    # ------------------------------------------------------------------
    print("\nReprice check (max abs over all instruments):")
    for method in methods:
        c = curves[method]
        worst = max(
            [abs(value_sofr_future(f, c)) for f in futures]
            + [abs(value_sofr_swap(s, c)) for s in swaps]
        )
        print(f"  {method:<7} max |reprice| = {worst:.2e}")

    # ------------------------------------------------------------------
    # 4. Plot: linear vs cubic against the discrete futures strip.
    # ------------------------------------------------------------------
    node_max = curves["cubic"].curve.node_times[-1]
    t = np.linspace(0.05, node_max, 600)
    t_3m = t[t + 0.25 <= node_max]

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    # Panel 1: full zero curve - watch cubic dip below the inputs near 4Y
    ax = axes[0, 0]
    for m in methods:
        zero = np.array([curves[m].curve.yield_at_time(x) for x in t])
        ax.plot(t, zero * 100, color=colors[m], lw=2, label=m, alpha=0.85)
    swap_t = np.array([s.maturity for s in swaps])
    swap_r = np.array([s.fixed_rate for s in swaps])
    ax.plot(swap_t, swap_r * 100, "ks", ms=7, label="Swap quotes")
    ax.set(xlabel="Maturity (years)", ylabel="Zero yield (%)",
           title="Fitted SOFR zero curve  (cubic overshoots ~3-5Y)")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 2: SHORT END - market futures strip vs fitted 3M forward
    ax = axes[0, 1]
    for f in futures:
        ax.hlines(f.implied_rate * 100, f.t_start, f.t_end, color="k", lw=4,
                  alpha=0.7, label="Futures-implied 3M" if f is futures[0] else None)
    for m in methods:
        fitted_3m = np.array([curves[m].compounded_rate(x, x + 0.25) for x in t_3m])
        ax.plot(t_3m, fitted_3m * 100, color=colors[m], lw=2, label=f"{m} 3M fwd")
    ax.set(xlabel="Maturity (years)", ylabel="3M rate (%)", xlim=(0, 2.6),
           title="Short end: futures strip vs fitted 3M forward")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 3: overnight forward - cubic oscillates, linear is stable
    ax = axes[1, 0]
    for m in methods:
        overnight = np.array([curves[m].overnight_rate(x) for x in t[1:]])
        ax.plot(t[1:], overnight * 100, color=colors[m], lw=2, label=m, alpha=0.85)
    ax.axvline(futures[-1].t_end, color="gray", ls="--", alpha=0.5)
    ax.set(xlabel="Maturity (years)", ylabel="Overnight forward (%)",
           title="Implied overnight SOFR  (cubic rings at the handover)")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 4: discount factors (both agree to the eye)
    ax = axes[1, 1]
    for m in methods:
        dfs = np.array([curves[m].discount_factor(x) for x in t])
        ax.plot(t, dfs, color=colors[m], lw=2, label=m, alpha=0.85)
    ax.set(xlabel="Maturity (years)", ylabel="Discount factor p(t)",
           title="SOFR discount curve")
    ax.grid(alpha=0.3); ax.legend()

    fig.tight_layout()
    path = output_path("fit_sofr_futures_swaps.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    print(f"\nPlot saved to: {path}")
    print("\nTakeaway: both fits reprice every instrument exactly, but cubic-on-")
    print("yields overshoots where the dense futures strip meets the sparse swap")
    print("grid - the overnight forward rings. Linear is tame. This is the very")
    print("reason real desks build the short end on forwards / meeting dates.")


if __name__ == "__main__":
    main(parse_args())
