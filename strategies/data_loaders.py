"""Data for the Nautilus backtest: instrument, hourly bars, funding rate updates.

Needs nautilus_trader (Python 3.13+, 2.x pre-release), see the README.

Inputs are the Parquet files written by funding_lab.fetch:
    data/binance_btc_klines_1h.parquet    (python -m funding_lab.fetch --klines)
    data/binance_btc.parquet              funding history
"""
from decimal import Decimal
from pathlib import Path
from typing import List

import pandas as pd
from nautilus_trader.model import Bar, BarType, FundingRateUpdate, InstrumentId
from nautilus_trader.testkit.providers import TestInstrumentProvider

from funding_lab.fetch import DATA_DIR, data_path, klines_path

BINANCE_INTERVAL_MINUTES = 480
HOUR_NS = 3600 * 1_000_000_000
FUNDING_LEAD_NS = 1_000_000_000  # a rate becomes visible this long before it settles
BAR_TYPE = BarType.from_str("BTCUSDT-PERP.BINANCE-1-HOUR-LAST-EXTERNAL")


def btcusdt_perp():
    """Binance BTCUSDT perpetual from Nautilus's own test instrument provider
    (price tick 0.1, size step 0.001, 5% initial / 2.5% maintenance margin)."""
    return TestInstrumentProvider.btcusdt_perp_binance()


def bars_from_klines(klines: pd.DataFrame, instrument, bar_type: BarType = BAR_TYPE) -> List[Bar]:
    """Hourly klines (index = candle open time, UTC) -> Nautilus Bars.

    A bar's timestamp is its *close* time (open + 1h): the OHLC is only known once the hour
    has finished, and stamping it with the open time would let a strategy see the future.
    """
    bars = []
    for open_time, row in klines.iterrows():
        close_ns = int(open_time.value) + HOUR_NS
        bars.append(Bar(
            bar_type,
            instrument.make_price(row["open"]),
            instrument.make_price(row["high"]),
            instrument.make_price(row["low"]),
            instrument.make_price(row["close"]),
            instrument.make_qty(row["volume"]),
            close_ns,
            close_ns,
        ))
    return bars


def funding_updates(funding: pd.DataFrame, instrument_id: InstrumentId,
                    interval_minutes: int = BINANCE_INTERVAL_MINUTES) -> List[FundingRateUpdate]:
    """Funding history (index = exchange time, column `rate`) -> FundingRateUpdate objects.

    The backtest exchange settles funding itself (it debits longs and credits shorts when the rate
    is positive), but only at a funding boundary: either `next_funding_ns`, or a `ts_event` that
    lands exactly on the `interval`. Exchange timestamps carry a few ms of jitter, so each print is
    rounded to its clean boundary B (08:00:00.000 and so on) and emitted as:

        rate          Decimal(str(float)), so 0.0001 stays exactly 0.0001
        next_funding_ns = B                 the exchange settles the rate at B
        ts_event/ts_init = B - 1 second     the strategy sees the rate just before it settles

    The 1 s lead lets a strategy be in position at settlement. It is a small simplification:
    live, only an estimate of the rate is visible that early.
    """
    updates = []
    for ts, rate in funding["rate"].items():
        boundary_ns = int(ts.round("min").value)
        seen_ns = boundary_ns - FUNDING_LEAD_NS
        updates.append(FundingRateUpdate(instrument_id, Decimal(str(rate)), seen_ns, seen_ns,
                                         interval_minutes, boundary_ns))
    return updates


def load_binance_btc(data_dir: Path = DATA_DIR):
    """Read the Parquet files and return (instrument, bars, funding updates)."""
    instrument = btcusdt_perp()
    klines = pd.read_parquet(klines_path("BTC", "1h", data_dir))
    funding = pd.read_parquet(data_path("binance", "BTC", data_dir))
    return instrument, bars_from_klines(klines, instrument), funding_updates(funding, instrument.id)
