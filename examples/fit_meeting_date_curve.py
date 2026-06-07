"""
Piecewise meeting-date curve vs a uniform cubic fit
===================================================

Modern OIS curves are built piecewise:

  * SHORT END (0-2Y): linear on FORWARD rates, with nodes on central-bank
    meeting dates - because the policy rate only moves at meetings.
  * LONG END (2Y+):  cubic spline on YIELDS, from standard swaps - because
    smoothness is the desired property there.

This script builds such a curve, then builds a *uniform* cubic curve through
the SAME zero yields, and compares them. The yields barely differ; the
forward curves differ a lot - the piecewise curve carries the meeting-date
structure that a uniform spline smooths away.

Run from the repo root:  ``python examples/fit_meeting_date_curve.py``
"""

import argparse
import os
import sys

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.piecewise_interpolation import (
    PiecewiseYieldCurve,
    create_meeting_date_curve_segment,
    create_swap_curve_segment,
)
from src.interpolation_methods import InterpolatedYieldCurve
from src.io_utils import enable_utf8_stdout, output_path
from src.market_data import load_meetings, load_curve_nodes


# ----------------------------------------------------------------------------
# 1. Short end: FOMC meeting dates (year fractions) and the expected forward
#    rate effective from each meeting. Here: a cutting cycle that steps the
#    forward down ~25bp every couple of meetings, then flattens.
# ----------------------------------------------------------------------------
MEETING_DATES = np.array(
    [0.10, 0.23, 0.36, 0.51, 0.63, 0.78, 0.90, 1.05,
     1.18, 1.30, 1.45, 1.58, 1.70, 1.85, 2.00]
)
MEETING_FORWARDS = np.array(
    [0.0433, 0.0433, 0.0408, 0.0408, 0.0383, 0.0383, 0.0358, 0.0358,
     0.0345, 0.0345, 0.0340, 0.0340, 0.0340, 0.0340, 0.0340]
)

# ----------------------------------------------------------------------------
# 2. Long end: swap maturities and zero yields (cubic on yields). The first
#    (2Y) node is overridden at build time with the short-end-implied zero so
#    the segment join is continuous.
# ----------------------------------------------------------------------------
SWAP_MATURITIES = np.array([2.0, 3.0, 5.0, 7.0, 10.0, 15.0, 20.0, 30.0])
SWAP_YIELDS = np.array([0.0345, 0.0345, 0.0360, 0.0375, 0.0385, 0.0395, 0.0398, 0.0395])


def build_piecewise(meeting_dates, meeting_forwards, swap_maturities, swap_yields):
    """Assemble the two-segment curve, making the 2Y join continuous."""
    short = create_meeting_date_curve_segment(meeting_dates, meeting_forwards)

    # Zero yield at the boundary implied by integrating the short forwards.
    short_only = PiecewiseYieldCurve([short])
    r_join = short_only.yield_at_time(meeting_dates[-1])

    swap_yields = np.asarray(swap_yields, dtype=float).copy()
    swap_yields[0] = r_join  # force continuity at the short/long boundary
    long = create_swap_curve_segment(swap_maturities, swap_yields)
    return PiecewiseYieldCurve([short, long]), swap_maturities, swap_yields


def build_uniform(piecewise, nodes):
    """Uniform cubic curve through the SAME zero yields at the node set."""
    node_yields = np.array([piecewise.yield_at_time(t) for t in nodes])
    return InterpolatedYieldCurve(nodes, node_yields, method="cubic")


def parse_args():
    p = argparse.ArgumentParser(
        description="Compare a piecewise meeting-date curve with a uniform cubic.")
    p.add_argument("meetings_csv", nargs="?",
                   help="CSV with columns t_years,forward")
    p.add_argument("swaps_csv", nargs="?",
                   help="CSV with columns tenor,yield (first row = boundary tenor)")
    p.add_argument("--decimal", action="store_true",
                   help="treat CSV rates as decimals rather than percent")
    return p.parse_args()


def main(args=None):
    enable_utf8_stdout()

    if args and args.meetings_csv:
        meeting_dates, meeting_forwards = load_meetings(args.meetings_csv, percent=not args.decimal)
        m_src = args.meetings_csv
    else:
        meeting_dates, meeting_forwards = MEETING_DATES, MEETING_FORWARDS
        m_src = "built-in sample"

    if args and args.swaps_csv:
        swap_maturities, swap_yields = load_curve_nodes(args.swaps_csv, percent=not args.decimal)
        s_src = args.swaps_csv
    else:
        swap_maturities, swap_yields = SWAP_MATURITIES, SWAP_YIELDS
        s_src = "built-in sample"

    print("=" * 70)
    print("PIECEWISE MEETING-DATE CURVE vs UNIFORM CUBIC")
    print("=" * 70)
    print(f"meetings source: {m_src}")
    print(f"swaps source:    {s_src}")

    piecewise, swap_t, swap_y = build_piecewise(
        meeting_dates, meeting_forwards, swap_maturities, swap_yields)

    # Node set used for the uniform comparison curve (meetings + swaps).
    nodes = np.unique(np.concatenate([meeting_dates, swap_maturities]))
    uniform = build_uniform(piecewise, nodes)

    boundary = meeting_dates[-1]
    print(f"\nShort end : {len(meeting_dates)} meeting-date nodes (linear on forwards)")
    print(f"Long end  : {len(swap_maturities)} swap nodes (cubic on yields)")
    print(f"{boundary:.0f}Y join   : zero yield = {piecewise.yield_at_time(boundary):.3%} (continuous)")

    # Compare forwards at a few short-end points.
    print("\nInstantaneous forward (bps difference, piecewise vs uniform):")
    print(f"  {'Tenor':<8}{'piecewise':>12}{'uniform':>12}{'diff(bps)':>12}")
    for t in [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75]:
        f_pw = piecewise.forward_rate(t)
        f_un = uniform.instantaneous_forward_rate(t)
        print(f"  {t:<8.2f}{f_pw:>11.3%}{f_un:>12.3%}{(f_pw - f_un) * 1e4:>11.1f}")

    # ------------------------------------------------------------------
    # Plot
    # ------------------------------------------------------------------
    t = np.linspace(meeting_dates[0], swap_maturities[-1], 700)
    t_short = t[t <= boundary + 0.5]

    y_pw = np.array([piecewise.yield_at_time(x) for x in t])
    y_un = np.array([uniform.yield_at_time(x) for x in t])
    f_pw = np.array([piecewise.forward_rate(x) for x in t])
    f_un = np.array([uniform.instantaneous_forward_rate(x) for x in t])
    f_pw_s = np.array([piecewise.forward_rate(x) for x in t_short])
    f_un_s = np.array([uniform.instantaneous_forward_rate(x) for x in t_short])

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    # Panel 1: zero yields (nearly identical)
    ax = axes[0, 0]
    ax.plot(t, y_pw * 100, "C0-", lw=2, label="Piecewise")
    ax.plot(t, y_un * 100, "C3--", lw=2, label="Uniform cubic")
    ax.plot(swap_t, swap_y * 100, "ks", ms=6, label="Swap nodes")
    ax.axvline(boundary, color="green", ls=":", lw=2, alpha=0.6)
    ax.set(xlabel="Maturity (years)", ylabel="Zero yield (%)",
           title="Zero yields (2Y segment boundary in green)")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 2: full forward curves
    ax = axes[0, 1]
    ax.plot(t, f_pw * 100, "C0-", lw=2, label="Piecewise")
    ax.plot(t, f_un * 100, "C3--", lw=2, label="Uniform cubic")
    ax.axvline(boundary, color="green", ls=":", lw=2, alpha=0.6)
    ax.set(xlabel="Maturity (years)", ylabel="Forward rate (%)",
           title="Forward curves (whole span)")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 3: SHORT END detail - meeting structure vs smoothing
    ax = axes[1, 0]
    ax.plot(t_short, f_pw_s * 100, "C0-", lw=2.5, label="Piecewise (meeting nodes)")
    ax.plot(t_short, f_un_s * 100, "C3--", lw=2.5, label="Uniform cubic")
    for md in meeting_dates[meeting_dates <= boundary + 0.5]:
        ax.axvline(md, color="gray", ls="--", alpha=0.3)
    ax.set(xlabel="Maturity (years)", ylabel="Forward rate (%)",
           title="Short end (0-2.5Y): meeting dates as dashed lines")
    ax.grid(alpha=0.3); ax.legend()

    # Panel 4: forward difference
    ax = axes[1, 1]
    ax.plot(t, (f_pw - f_un) * 1e4, "purple", lw=2)
    ax.axhline(0, color="k", alpha=0.3)
    ax.axvline(boundary, color="green", ls=":", lw=2, alpha=0.6)
    ax.set(xlabel="Maturity (years)", ylabel="Forward difference (bps)",
           title="Piecewise - Uniform (forward rates)")
    ax.grid(alpha=0.3)

    fig.tight_layout()
    path = output_path("fit_meeting_date_curve.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    print(f"\nPlot saved to: {path}")
    print("\nTakeaway: the two curves give almost identical zero yields, but the")
    print("piecewise curve keeps the meeting-date forward structure (linear")
    print("between meetings) that the uniform cubic blurs into a smooth bow.")


if __name__ == "__main__":
    main(parse_args())
