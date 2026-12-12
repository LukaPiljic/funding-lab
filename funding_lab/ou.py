"""Mean reversion of funding: AR(1) fit, Ornstein-Uhlenbeck parameters, fair implied APR.

Floats, not Decimal: this is statistics on a fitted model, not accounting.

The series is the *daily funding rate* (the sum of that day's funding prints, as a fraction),
so a daily value of 0.0003 is 0.03% per day = 10.95% APR.

Run after fetch.py:  python -m funding_lab.ou
"""
import argparse
import math
from typing import Tuple

import numpy as np
import pandas as pd

from funding_lab.analysis import load

PERIODS_PER_DAY = {"binance": 3, "hyperliquid": 24}
DAYS_PER_YEAR = 365
HORIZONS_DAYS = (30, 90)
RECENT_DAYS = 7  # today's level x0 is the mean of the last week, so one noisy day doesn't drive it


def daily_funding(df: pd.DataFrame, periods_per_day: int) -> pd.Series:
    """Sum funding prints into one value per UTC day, keeping only complete days.

    Timestamps are floored to the hour first so exchange jitter (a few ms) can't move a print.
    """
    rate = df["rate"].copy()
    rate.index = rate.index.floor("h")
    grouped = rate.resample("1D")
    daily = grouped.sum()
    return daily[grouped.count() == periods_per_day]


def fit_ar1(x: pd.Series) -> Tuple[float, float]:
    """OLS fit of x_t = c + phi * x_{t-1} + noise. Returns (c, phi)."""
    values = np.asarray(x, dtype=float)
    if len(values) < 3:
        raise ValueError(f"need at least 3 observations to fit an AR(1), got {len(values)}")
    lagged, current = values[:-1], values[1:]
    if np.var(lagged) == 0:
        raise ValueError("series is constant, so phi is not identified")
    phi, c = np.polyfit(lagged, current, 1)
    return float(c), float(phi)


def to_ou(c: float, phi: float, dt_days: float = 1.0) -> Tuple[float, float, float]:
    """AR(1) -> continuous-time OU: returns (speed a, long-run level b, half-life), time in days.

    a = -ln(phi) / dt,  b = c / (1 - phi),  half-life = ln 2 / a.
    Needs 0 < phi < 1; otherwise the series does not mean-revert (or flips sign every step).
    """
    if not 0 < phi < 1:
        raise ValueError(f"phi must be in (0, 1) for mean reversion, got {phi}")
    a = -math.log(phi) / dt_days
    return a, c / (1 - phi), math.log(2) / a


def fair_implied_apr(x0: float, a: float, b: float, horizon_days: float) -> float:
    """Expected average funding over the next `horizon_days`, annualised.

    Under OU the expected path is E[x_t] = b + (x0 - b) * exp(-a t); its time average over
    [0, H] is b + (x0 - b) * (1 - exp(-a H)) / (a H). This is the fixed APR at which a swap
    on funding would break even in expectation.
    """
    if a <= 0:
        raise ValueError(f"a must be positive, got {a}")
    if horizon_days <= 0:
        raise ValueError(f"horizon_days must be positive, got {horizon_days}")
    average = b + (x0 - b) * (-math.expm1(-a * horizon_days)) / (a * horizon_days)
    return average * DAYS_PER_YEAR


def analyse(venue: str, coin: str) -> dict:
    daily = daily_funding(load(venue, coin), PERIODS_PER_DAY[venue])
    c, phi = fit_ar1(daily)
    a, b, half_life = to_ou(c, phi)
    x0 = float(daily.iloc[-RECENT_DAYS:].mean())
    result = {
        "venue": venue, "coin": coin, "days": len(daily), "phi": phi, "half_life_days": half_life,
        "long_run_apr": b * DAYS_PER_YEAR, "current_apr": x0 * DAYS_PER_YEAR,
    }
    for horizon in HORIZONS_DAYS:
        result[f"fair_apr_{horizon}d"] = fair_implied_apr(x0, a, b, horizon)
    return result


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Fit mean reversion to daily funding")
    parser.add_argument("--coins", nargs="+", default=["BTC", "ETH"])
    args = parser.parse_args(argv)

    rows = [analyse(venue, coin.upper()) for coin in args.coins for venue in PERIODS_PER_DAY]
    table = pd.DataFrame(rows).set_index(["coin", "venue"])
    pct = {col: "{:.2%}".format for col in table.columns if col.endswith("apr") or "_apr_" in col}
    print(table.to_string(formatters={**pct, "phi": "{:.3f}".format, "half_life_days": "{:.1f}".format}))


if __name__ == "__main__":
    main()
