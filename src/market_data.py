"""
CSV loaders for market quotes
=============================

Small, dependency-light readers so the example scripts can fit curves from a
file of real quotes instead of an inline Python dict.

Conventions
-----------
* Files are plain CSV with a header row. A leading ``#`` marks a comment line
  (skipped). Excel UTF-8 BOMs are handled.
* Column names are matched case-insensitively and accept a few aliases
  (e.g. ``tenor`` / ``maturity`` / ``term``), so you don't have to match an
  exact schema.
* **Rates are read as percent by default** (``4.20`` -> ``0.0420``) because
  that's how they're quoted on-screen. Pass ``percent=False`` if your file
  already holds decimals (``0.0420``). A trailing ``%`` in a cell (``4.20%``)
  always forces percent regardless of the flag. Futures **prices** are never
  rescaled.
"""

import csv
from typing import Dict, List, Tuple

import numpy as np


def _rows(path: str) -> List[dict]:
    """Read CSV rows as dicts, skipping blank and ``#``-comment lines."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        lines = [ln for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ValueError(f"No data rows found in {path}")
    return list(csv.DictReader(lines))


def _pick(row: dict, *aliases: str) -> str:
    """Return the first non-empty cell whose column matches one of *aliases*."""
    norm = {(k or "").strip().lower(): v for k, v in row.items()}
    for alias in aliases:
        if alias in norm and str(norm[alias]).strip() != "":
            return str(norm[alias]).strip()
    raise KeyError(f"none of {aliases} found in columns {list(norm)}")


def _rate(text: str, percent: bool) -> float:
    """Parse a rate cell to a decimal. A trailing '%' forces percent."""
    text = text.strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text) / 100.0 if percent else float(text)


def load_swaps(path: str, percent: bool = True) -> Dict[float, float]:
    """Load ``tenor, rate`` rows into ``{tenor_years: rate_decimal}``.

    Tenor aliases: tenor, tenor_years, maturity, maturity_years, term.
    Rate aliases:  rate, par_rate, swap_rate, yield.
    """
    out: Dict[float, float] = {}
    for row in _rows(path):
        tenor = float(_pick(row, "tenor", "tenor_years", "maturity", "maturity_years", "term"))
        rate = _rate(_pick(row, "rate", "par_rate", "swap_rate", "yield"), percent)
        out[tenor] = rate
    return out


def load_curve_nodes(path: str, percent: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    """Like :func:`load_swaps` but returns sorted ``(tenors, rates)`` arrays."""
    quotes = load_swaps(path, percent)
    tenors = np.array(sorted(quotes))
    rates = np.array([quotes[t] for t in tenors])
    return tenors, rates


def load_futures(path: str) -> List[Tuple[str, float, float, float]]:
    """Load ``code, t_start, t_end, price`` rows into a list of tuples.

    Code aliases: code, contract, ticker. Start: t_start, start, start_years.
    End: t_end, end, end_years. Price: price, px.
    """
    futures: List[Tuple[str, float, float, float]] = []
    for row in _rows(path):
        code = _pick(row, "code", "contract", "ticker")
        t_start = float(_pick(row, "t_start", "start", "start_years"))
        t_end = float(_pick(row, "t_end", "end", "end_years"))
        price = float(_pick(row, "price", "px"))
        futures.append((code, t_start, t_end, price))
    return futures


def load_meetings(path: str, percent: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    """Load ``t_years, forward`` rows into sorted ``(dates, forwards)`` arrays.

    Date aliases: t_years, t, date_frac, tenor, years.
    Forward aliases: forward, fwd, rate.
    """
    dates: List[float] = []
    forwards: List[float] = []
    for row in _rows(path):
        dates.append(float(_pick(row, "t_years", "t", "date_frac", "tenor", "years")))
        forwards.append(_rate(_pick(row, "forward", "fwd", "rate"), percent))
    order = np.argsort(dates)
    return np.array(dates)[order], np.array(forwards)[order]
