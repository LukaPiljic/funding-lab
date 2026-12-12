"""Day 5: AR(1) / Ornstein-Uhlenbeck fit of funding and the fair implied APR."""
import math

import numpy as np
import pandas as pd
import pytest

from funding_lab.ou import daily_funding, fair_implied_apr, fit_ar1, to_ou


def simulate_ar1(c, phi, n, sigma=0.1, seed=0):
    rng = np.random.default_rng(seed)
    x = np.empty(n)
    x[0] = c / (1 - phi)
    for t in range(1, n):
        x[t] = c + phi * x[t - 1] + sigma * rng.standard_normal()
    return pd.Series(x)


# ---- fit ----------------------------------------------------------------------

def test_fit_recovers_known_parameters():
    c, phi = fit_ar1(simulate_ar1(c=0.2, phi=0.8, n=20_000))
    assert phi == pytest.approx(0.8, abs=0.02)
    assert c == pytest.approx(0.2, abs=0.05)


def test_fit_is_exact_on_noiseless_series():
    # x_t = 1 + 0.5 * x_{t-1} starting at 4: 4, 3, 2.5, 2.25, ...
    x = pd.Series([4.0, 3.0, 2.5, 2.25, 2.125])
    c, phi = fit_ar1(x)
    assert (c, phi) == (pytest.approx(1.0), pytest.approx(0.5))


def test_fit_rejects_short_series():
    with pytest.raises(ValueError):
        fit_ar1(pd.Series([1.0, 2.0]))


def test_fit_rejects_constant_series():
    with pytest.raises(ValueError):
        fit_ar1(pd.Series([0.001] * 50))


# ---- OU parameters ------------------------------------------------------------

def test_half_life_is_one_day_when_phi_is_half():
    a, b, half_life = to_ou(c=1.0, phi=0.5)
    assert half_life == pytest.approx(1.0)
    assert a == pytest.approx(math.log(2))
    assert b == pytest.approx(2.0)  # c / (1 - phi)


def test_dt_rescales_speed_but_not_level():
    a_daily, b_daily, _ = to_ou(c=1.0, phi=0.5, dt_days=1.0)
    a_half, b_half, hl_half = to_ou(c=1.0, phi=0.5, dt_days=0.5)
    assert a_half == pytest.approx(2 * a_daily)
    assert b_half == pytest.approx(b_daily)
    assert hl_half == pytest.approx(0.5)


@pytest.mark.parametrize("phi", [0.0, -0.3, 1.0, 1.2])
def test_to_ou_rejects_no_mean_reversion(phi):
    with pytest.raises(ValueError):
        to_ou(c=0.1, phi=phi)


# ---- fair implied APR ---------------------------------------------------------

def test_fair_apr_at_long_run_level_is_level_times_365():
    assert fair_implied_apr(x0=0.0003, a=0.1, b=0.0003, horizon_days=30) == pytest.approx(0.0003 * 365)


def test_fair_apr_short_horizon_is_todays_level():
    assert fair_implied_apr(x0=0.001, a=0.1, b=0.0003, horizon_days=1e-9) == pytest.approx(0.001 * 365)


def test_fair_apr_long_horizon_tends_to_long_run_level():
    assert fair_implied_apr(x0=0.001, a=0.1, b=0.0003, horizon_days=100_000) == pytest.approx(0.0003 * 365, rel=1e-3)


def test_fair_apr_matches_numerical_average_of_expected_path():
    x0, a, b, horizon = 0.001, 0.2, 0.0003, 30
    n = 200_000
    t = (np.arange(n) + 0.5) * horizon / n  # midpoint rule: the mean of these is the time average
    path = b + (x0 - b) * np.exp(-a * t)
    assert fair_implied_apr(x0, a, b, horizon) == pytest.approx(path.mean() * 365, rel=1e-6)


def test_fair_apr_between_today_and_long_run():
    apr = fair_implied_apr(x0=0.001, a=0.1, b=0.0003, horizon_days=30)
    assert 0.0003 * 365 < apr < 0.001 * 365


@pytest.mark.parametrize("a, horizon", [(0.0, 30), (-0.1, 30), (0.1, 0), (0.1, -5)])
def test_fair_apr_rejects_bad_inputs(a, horizon):
    with pytest.raises(ValueError):
        fair_implied_apr(0.001, a, 0.0003, horizon)


# ---- daily series -------------------------------------------------------------

def test_daily_funding_sums_full_days_and_drops_partial_ones():
    # Binance-style: 3 prints a day. Day 1 complete, day 2 has only 2 prints.
    idx = pd.to_datetime(
        ["2026-01-01 00:00", "2026-01-01 08:00", "2026-01-01 16:00", "2026-01-02 00:00", "2026-01-02 08:00"],
        utc=True)
    df = pd.DataFrame({"rate": [0.0001, 0.0002, 0.0003, 0.0004, 0.0005]}, index=idx)
    daily = daily_funding(df, periods_per_day=3)
    assert len(daily) == 1
    assert daily.iloc[0] == pytest.approx(0.0006)


def test_daily_funding_ignores_millisecond_jitter():
    # Hyperliquid-style: 24 hourly prints with a few ms of jitter still make one day.
    idx = pd.date_range("2026-01-01 00:00", periods=24, freq="h", tz="UTC") + pd.Timedelta(milliseconds=7)
    df = pd.DataFrame({"rate": [0.00001] * 24}, index=idx)
    daily = daily_funding(df, periods_per_day=24)
    assert len(daily) == 1
    assert daily.iloc[0] == pytest.approx(0.00024)
