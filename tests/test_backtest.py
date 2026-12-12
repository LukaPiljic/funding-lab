"""Day 7: run the funding-carry strategy through a real Nautilus backtest on synthetic data.

Prices are flat at 100,000 so every expected number can be worked out by hand:
    funding per print = 0.1 BTC * 100,000 * rate        (0.03% -> 3.00 USDT)
    taker fee per fill = 0.1 BTC * 100,000 * 0.0005     (5.00 USDT)
Skipped unless nautilus_trader is installed (Python 3.13+, see README).
"""
from decimal import Decimal

import pandas as pd
import pytest

pytest.importorskip("nautilus_trader")

from strategies.data_loaders import bars_from_klines, btcusdt_perp, funding_updates  # noqa: E402
from strategies.run_backtest import run_backtest  # noqa: E402

D = Decimal
PRICE = 100_000.0
HIGH, LOW = 0.0003, 0.000005  # per 8h: 32.85% APR and 0.55% APR


def synthetic(rates, start="2026-01-01 00:00", hours=None):
    """Flat hourly bars plus one funding print per 8h with the given rates (08:00, 16:00, 00:00, ...)."""
    hours = hours or 8 * len(rates) + 8
    klines = pd.DataFrame({"open": PRICE, "high": PRICE, "low": PRICE, "close": PRICE, "volume": 10.0},
                          index=pd.date_range(start, periods=hours, freq="h", tz="UTC", name="ts"))
    prints = pd.date_range(pd.Timestamp(start, tz="UTC") + pd.Timedelta(hours=8), periods=len(rates), freq="8h")
    prints = prints + pd.Timedelta(milliseconds=3)  # exchange jitter, as in the real data
    funding = pd.DataFrame({"rate": rates}, index=pd.DatetimeIndex(prints, name="ts"))
    instrument = btcusdt_perp()
    return instrument, bars_from_klines(klines, instrument), funding_updates(funding, instrument.id)


def run(rates, enter="0.08", exit_="0.03"):
    instrument, bars, funding = synthetic(rates)
    return run_backtest(instrument, bars, funding, D("0.1"), D(enter), D(exit_))


def test_high_funding_is_entered_once_and_collected_exactly():
    # Six high prints. The strategy acts on print 1 (already settled) just before print 2 settles,
    # so it is short for prints 2..6: five payments of 0.1 * 100,000 * 0.0003 = 3.00 each.
    result = run([HIGH] * 6)
    assert result["entries"] == 1 and result["exits"] == 0  # the closing fill is on_stop, not a decision
    assert result["funding_payments"] == 5
    assert result["funding_pnl"] == D("15.00")


def test_flat_price_means_zero_price_pnl_and_two_taker_fills_of_fees():
    result = run([HIGH] * 6)
    assert result["price_pnl"] == 0
    assert result["fees"] == D("10.00")  # entry + the close at the end, 5.00 each


def test_engine_balance_change_equals_price_pnl_plus_funding_minus_fees():
    result = run([HIGH] * 6)
    assert result["account_pnl"] == result["net_pnl"]
    assert result["net_pnl"] == result["funding_pnl"] - result["fees"]


def test_low_funding_never_enters():
    result = run([LOW] * 6)
    assert result["entries"] == 0 and result["round_trips"] == 0
    assert result["funding_pnl"] == 0 and result["fees"] == 0 and result["account_pnl"] == 0


def test_negative_funding_never_enters():
    result = run([-HIGH] * 6)
    assert result["entries"] == 0 and result["funding_payments"] == 0


def test_exits_when_funding_collapses():
    result = run([HIGH] * 3 + [LOW] * 5)
    assert result["entries"] == 1 and result["exits"] == 1


def test_short_pays_when_funding_turns_negative_while_held():
    # Enter after print 1, then never exit (exit threshold at -500% APR). Prints 2..6 settle against
    # the short: +3.00 for print 2 (high), then 4 x -3.00 for the negative prints = -9.00.
    instrument, bars, funding = synthetic([HIGH, HIGH, -HIGH, -HIGH, -HIGH, -HIGH])
    result = run_backtest(instrument, bars, funding, D("0.1"), D("0.08"), D("-5"))
    assert result["funding_payments"] == 5
    assert result["funding_pnl"] == D("-9.00")
    assert result["exits"] == 0


def test_decision_uses_the_previous_settled_rate_not_the_one_about_to_settle():
    # Only print 1 is high. The strategy enters on it just before print 2 settles, even though print 2
    # is low: it cannot see print 2 yet, so it is paid print 2 (0.1 * 100,000 * 0.000005 = 0.05).
    # Before print 3 it has seen print 2's low rate and exits first, so print 3 is not paid.
    result = run([HIGH, LOW, LOW, LOW])
    assert result["entries"] == 1 and result["exits"] == 1
    assert result["funding_payments"] == 1
    assert result["funding_pnl"] == D("0.05")


def test_no_trades_gives_zero_everything():
    result = run([LOW] * 3)
    assert result["round_trips"] == 0 and result["net_pnl"] == 0
