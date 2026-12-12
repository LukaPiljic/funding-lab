"""Day 7: convert our Parquet data into Nautilus objects. Skipped unless nautilus_trader is installed
(it needs Python 3.13+, see README)."""
from decimal import Decimal

import pandas as pd
import pytest

pytest.importorskip("nautilus_trader")

from nautilus_trader.model import Bar, FundingRateUpdate  # noqa: E402

from strategies.data_loaders import (  # noqa: E402
    BAR_TYPE,
    FUNDING_LEAD_NS,
    HOUR_NS,
    btcusdt_perp,
    bars_from_klines,
    funding_updates,
)

HOUR = pd.Timedelta(hours=1)


def klines(n=3):
    idx = pd.date_range("2026-01-01 00:00", periods=n, freq="h", tz="UTC", name="ts")
    return pd.DataFrame({"open": [100.0, 101.0, 102.0][:n], "high": [102.0, 103.0, 104.0][:n],
                         "low": [99.0, 100.0, 101.0][:n], "close": [101.0, 102.0, 103.0][:n],
                         "volume": [12.5, 8.25, 3.0][:n]}, index=idx)


def funding(n=2):
    # Binance prints with a few ms of jitter, as in the real data
    idx = pd.DatetimeIndex(["2026-01-01 08:00:00.003", "2026-01-01 16:00:00.007"][:n], tz="UTC", name="ts")
    return pd.DataFrame({"rate": [0.0001, -0.00025][:n], "apr": [0.1095, -0.27375][:n]}, index=idx)


def test_instrument_is_the_binance_btc_perp():
    inst = btcusdt_perp()
    assert str(inst.id) == "BTCUSDT-PERP.BINANCE"


def test_bars_have_the_right_type_and_values():
    inst = btcusdt_perp()
    bars = bars_from_klines(klines(), inst)
    assert len(bars) == 3 and all(isinstance(b, Bar) for b in bars)
    assert str(bars[0].bar_type) == str(BAR_TYPE)
    assert float(bars[0].open) == 100.0 and float(bars[0].close) == 101.0
    assert float(bars[1].volume) == 8.25


def test_bar_timestamp_is_the_close_time_not_the_open_time():
    # A bar is only known once it has closed, so ts_event is open + 1h. This avoids look-ahead.
    inst = btcusdt_perp()
    df = klines(1)
    bar = bars_from_klines(df, inst)[0]
    open_ns = int(df.index[0].value)
    assert bar.ts_event == open_ns + HOUR_NS
    assert bar.ts_init == bar.ts_event


def test_funding_updates_use_decimal_rates_and_interval():
    inst = btcusdt_perp()
    updates = funding_updates(funding(), inst.id, interval_minutes=480)
    assert len(updates) == 2 and all(isinstance(u, FundingRateUpdate) for u in updates)
    assert updates[0].rate == Decimal("0.0001")
    assert updates[1].rate == Decimal("-0.00025")  # str(float) round trip, no binary noise
    assert updates[0].interval == 480


def test_funding_settles_on_the_clean_boundary_and_is_visible_one_second_before():
    # Exchange prints 08:00:00.003 and 16:00:00.007; the backtest exchange needs the clean
    # boundary (next_funding_ns) to settle funding, so the jitter is rounded away.
    inst = btcusdt_perp()
    updates = funding_updates(funding(), inst.id, interval_minutes=480)
    eight = int(pd.Timestamp("2026-01-01 08:00", tz="UTC").value)
    sixteen = int(pd.Timestamp("2026-01-01 16:00", tz="UTC").value)
    assert [u.next_funding_ns for u in updates] == [eight, sixteen]
    assert [u.ts_event for u in updates] == [eight - FUNDING_LEAD_NS, sixteen - FUNDING_LEAD_NS]
    assert all(u.ts_init == u.ts_event for u in updates)


def test_jitter_before_the_boundary_rounds_to_the_same_boundary():
    inst = btcusdt_perp()
    early = pd.DataFrame({"rate": [0.0001]}, index=pd.DatetimeIndex(["2026-01-01 07:59:59.998"], tz="UTC"))
    update = funding_updates(early, inst.id)[0]
    assert update.next_funding_ns == int(pd.Timestamp("2026-01-01 08:00", tz="UTC").value)


def test_empty_inputs_give_empty_lists():
    inst = btcusdt_perp()
    assert bars_from_klines(klines(0), inst) == []
    assert funding_updates(funding(0), inst.id, 480) == []
