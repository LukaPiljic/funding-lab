"""Day 8: Welford running statistics and the rolling z-score, checked against numpy / pandas."""
import math

import numpy as np
import pandas as pd
import pytest

from funding_lab.fetch import data_path
from funding_lab.rolling import RollingZScore, Welford


# ---- Welford ------------------------------------------------------------------

def test_welford_matches_numpy_on_random_data():
    rng = np.random.default_rng(1)
    data = rng.normal(loc=5.0, scale=3.0, size=10_000)
    w = Welford()
    for x in data:
        w.update(x)
    assert w.count == len(data)
    assert w.mean == pytest.approx(data.mean(), rel=1e-12)
    assert w.variance == pytest.approx(data.var(ddof=1), rel=1e-10)
    assert w.std == pytest.approx(data.std(ddof=1), rel=1e-10)


def test_welford_is_stable_with_a_large_offset():
    # The naive sum(x^2) - n*mean^2 formula loses all precision here; Welford does not.
    rng = np.random.default_rng(2)
    data = 1e9 + rng.normal(size=5_000)
    w = Welford()
    for x in data:
        w.update(x)
    assert w.variance == pytest.approx(data.var(ddof=1), rel=1e-6)


def test_welford_empty_and_single_value():
    w = Welford()
    assert math.isnan(w.mean)
    assert math.isnan(w.variance)
    w.update(3.0)
    assert w.mean == 3.0
    assert math.isnan(w.variance)  # a sample variance needs two values


def test_welford_remove_undoes_update():
    data = [1.0, 4.0, 2.0, 8.0, 5.0]
    w = Welford()
    for x in data:
        w.update(x)
    w.remove(1.0)
    rest = np.array(data[1:])
    assert w.count == 4
    assert w.mean == pytest.approx(rest.mean())
    assert w.variance == pytest.approx(rest.var(ddof=1))


def test_welford_remove_last_value_resets():
    w = Welford()
    w.update(7.0)
    w.remove(7.0)
    assert w.count == 0
    assert math.isnan(w.mean)


def test_welford_remove_from_empty_raises():
    with pytest.raises(ValueError):
        Welford().remove(1.0)


# ---- rolling z-score ----------------------------------------------------------

def test_zscore_is_none_until_window_is_full():
    z = RollingZScore(window=3)
    assert z.update(1.0) is None
    assert z.update(2.0) is None
    assert z.update(3.0) is not None


def test_zscore_hand_computed():
    # window [1, 2, 3]: mean 2, sample std 1, so z of the newest value 3 is (3 - 2) / 1 = 1
    z = RollingZScore(window=3)
    for x in (1.0, 2.0):
        z.update(x)
    assert z.update(3.0) == pytest.approx(1.0)
    # window [2, 3, 10]: mean 5, sample var ((9 + 4 + 25) / 2) = 19
    assert z.update(10.0) == pytest.approx((10 - 5) / math.sqrt(19))


def test_zscore_matches_pandas_rolling_on_random_data():
    rng = np.random.default_rng(3)
    s = pd.Series(rng.normal(size=10_000))
    window = 50
    expected = (s - s.rolling(window).mean()) / s.rolling(window).std()
    z = RollingZScore(window)
    got = pd.Series([z.update(x) for x in s], dtype=float)
    pd.testing.assert_series_equal(got.iloc[window - 1:], expected.iloc[window - 1:], check_names=False, atol=1e-8)
    assert got.iloc[:window - 1].isna().all()


def test_zscore_is_zero_for_a_constant_window():
    z = RollingZScore(window=5)
    out = [z.update(0.0001) for _ in range(10)]
    assert out[4:] == [0.0] * 6


def test_zscore_is_zero_for_a_constant_window_after_varied_history():
    z = RollingZScore(window=5)
    for x in (0.0003, -0.0002, 0.0007, 0.0001, 0.0009, -0.0004, 0.0006):
        z.update(x)
    out = [z.update(0.0001) for _ in range(20)]
    assert out[-1] == 0.0
    assert out[-1] is not None


def test_zscore_has_no_drift_over_a_long_stream():
    rng = np.random.default_rng(4)
    s = pd.Series(rng.normal(scale=1e-4, size=200_000))
    window = 100
    z = RollingZScore(window)
    last = None
    for x in s:
        last = z.update(x)
    tail = s.iloc[-window:]
    assert last == pytest.approx((tail.iloc[-1] - tail.mean()) / tail.std(), rel=1e-6)


@pytest.mark.parametrize("window", [0, 1, -3])
def test_zscore_rejects_tiny_windows(window):
    with pytest.raises(ValueError):
        RollingZScore(window)


@pytest.mark.skipif(not data_path("binance", "BTC").exists(), reason="run python -m funding_lab.fetch first")
def test_zscore_on_real_btc_funding_matches_pandas():
    rate = pd.read_parquet(data_path("binance", "BTC"))["rate"]
    window = 21  # one week of 8h prints
    expected = (rate - rate.rolling(window).mean()) / rate.rolling(window).std()
    z = RollingZScore(window)
    got = pd.Series([z.update(x) for x in rate], index=rate.index, dtype=float)
    warmed_up = expected.notna()
    assert warmed_up.sum() == len(rate) - (window - 1)
    pd.testing.assert_series_equal(got[warmed_up], expected[warmed_up], check_names=False, atol=1e-6)
    assert got[~warmed_up].isna().all()
