"""Tests for the CSV market-data loaders."""

import numpy as np
import pytest

from src.market_data import load_swaps, load_curve_nodes, load_futures, load_meetings


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_load_swaps_percent_and_comments(tmp_path):
    path = _write(tmp_path, "s.csv",
                  "# a comment\ntenor,rate\n1,4.20\n\n5,3.80\n")
    swaps = load_swaps(path)  # percent by default
    assert swaps == {1.0: pytest.approx(0.042), 5.0: pytest.approx(0.038)}


def test_load_swaps_decimal_mode(tmp_path):
    path = _write(tmp_path, "s.csv", "tenor,rate\n2,0.0395\n")
    assert load_swaps(path, percent=False)[2.0] == pytest.approx(0.0395)


def test_trailing_percent_sign_forces_percent(tmp_path):
    path = _write(tmp_path, "s.csv", "tenor,rate\n2,3.95%\n")
    # Even in decimal mode, an explicit '%' is treated as percent.
    assert load_swaps(path, percent=False)[2.0] == pytest.approx(0.0395)


def test_column_aliases_and_bom(tmp_path):
    # BOM + alias headers (maturity / yield) should still parse.
    path = _write(tmp_path, "s.csv", "﻿maturity,yield\n10,3.88\n")
    assert load_swaps(path)[10.0] == pytest.approx(0.0388)


def test_load_curve_nodes_sorted(tmp_path):
    path = _write(tmp_path, "s.csv", "tenor,rate\n5,3.8\n1,4.2\n2,3.95\n")
    tenors, rates = load_curve_nodes(path)
    np.testing.assert_allclose(tenors, [1, 2, 5])
    np.testing.assert_allclose(rates, [0.042, 0.0395, 0.038])


def test_load_futures(tmp_path):
    path = _write(tmp_path, "f.csv",
                  "code,t_start,t_end,price\nSR3-1,0.25,0.50,95.70\n")
    futures = load_futures(path)
    assert futures == [("SR3-1", 0.25, 0.50, 95.70)]


def test_load_meetings_sorted(tmp_path):
    path = _write(tmp_path, "m.csv",
                  "t_years,forward\n0.50,4.10\n0.10,4.33\n")
    dates, fwds = load_meetings(path)
    np.testing.assert_allclose(dates, [0.10, 0.50])
    np.testing.assert_allclose(fwds, [0.0433, 0.0410])


def test_missing_column_raises(tmp_path):
    path = _write(tmp_path, "s.csv", "tenor,coupon\n1,4.2\n")
    with pytest.raises(KeyError):
        load_swaps(path)
