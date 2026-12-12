"""Run the funding-carry backtest on the downloaded Binance BTC data.

Setup (Python 3.13+ environment with nautilus_trader, see README), then:
    python -m funding_lab.fetch --coins BTC --klines     # data/*.parquet
    python -m strategies.run_backtest

Prints the fills, positions and account reports, then a summary that splits the result into
perp price PnL, funding PnL and fees. The strategy is only the perp leg of a basis trade (no
spot hedge), so price PnL is directional; funding PnL minus fees is the carry it is built to earn.
"""
import argparse
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.common import LogLevel
from nautilus_trader.config import BacktestEngineConfig, LoggerConfig
from nautilus_trader.execution import MakerTakerFeeModel
from nautilus_trader.model import AccountType, Currency, Money, OmsType, TraderId, Venue

from funding_lab.fetch import DATA_DIR
from strategies.data_loaders import BAR_TYPE, load_binance_btc
from strategies.funding_carry import FundingCarry, FundingCarryConfig

USDT = Currency.from_str("USDT")
VENUE = Venue("BINANCE")
STARTING_BALANCE = Decimal(10_000)
MAKER_FEE = Decimal("0.0002")  # 0.02%, Binance USD-M futures base tier (assumption, check your tier)
TAKER_FEE = Decimal("0.0005")  # 0.05%


def run_backtest(instrument, bars: List, funding: List, trade_size: Decimal = Decimal("0.1"),
                 enter_apr: Decimal = Decimal("0.08"), exit_apr: Decimal = Decimal("0.03"),
                 print_reports: bool = False) -> dict:
    """Run one backtest and return a dict of results (also used by the tests)."""
    engine = BacktestEngine(config=BacktestEngineConfig(
        trader_id=TraderId.from_str("BACKTESTER-001"),
        logging=LoggerConfig(stdout_level=LogLevel.ERROR),
    ))
    try:
        engine.add_venue(
            venue=VENUE,
            oms_type=OmsType.NETTING,
            account_type=AccountType.MARGIN,
            base_currency=USDT,
            starting_balances=[Money(float(STARTING_BALANCE), USDT)],
            fee_model=MakerTakerFeeModel(maker_rate=MAKER_FEE, taker_rate=TAKER_FEE),
        )
        engine.add_instrument(instrument)
        engine.add_data(bars)
        engine.add_data(funding)
        strategy = FundingCarry(FundingCarryConfig(
            instrument_id=instrument.id, bar_type=BAR_TYPE, trade_size=trade_size,
            enter_apr=enter_apr, exit_apr=exit_apr,
        ))
        engine.add_strategy(strategy)
        engine.run()

        if print_reports:
            print(engine.generate_order_fills_report())
            print(engine.generate_positions_report())
            print(engine.generate_account_report(venue=VENUE))
        return _summarise(engine, strategy)
    finally:
        engine.dispose()


def _amount(cell) -> Decimal:
    """'4.66793000 USDT' -> Decimal('4.66793000'). The reports hand us strings."""
    return Decimal(str(cell).split()[0])


def _summarise(engine: BacktestEngine, strategy: FundingCarry) -> dict:
    """Split the run into price PnL, funding PnL and fees.

    Price PnL and fees come from the fills, not from positions: on a NETTING venue the cache holds
    only the current position, and earlier entry/exit cycles survive only as snapshots in the
    positions report. Price PnL is the signed cash flow of every fill, plus the open remainder
    (if any) marked at the last bar. Funding PnL is the sum of the FUNDING adjustments the backtest
    exchange booked on the positions when it settled each FundingRateUpdate.

    The engine's account balance change must equal price PnL + funding PnL - fees; `account_pnl`
    is returned so callers and tests can check that.
    """
    fills = engine.generate_order_fills_report()
    cash = Decimal(0)
    net_qty = Decimal(0)  # bought minus sold
    fees = Decimal(0)
    for _, fill in fills.iterrows():
        qty, px = Decimal(fill["filled_qty"]), Decimal(fill["avg_px"])
        sign = 1 if fill["side"] == "BUY" else -1
        cash -= sign * qty * px
        net_qty += sign * qty
        fees += sum((_amount(c) for c in fill["commissions"]), Decimal(0))
    price_pnl = cash
    if net_qty:  # still holding at the end: mark the remainder at the last bar's close
        price_pnl += net_qty * Decimal(str(engine.cache.bar(BAR_TYPE).close))

    funding_pnl, funding_payments = Decimal(0), 0
    positions = engine.generate_positions_report()
    for adjustments in (positions["adjustments"] if "adjustments" in positions else []):  # no trades: empty report
        for adjustment in adjustments:
            if adjustment["adjustment_type"] == "FUNDING":
                funding_pnl += _amount(adjustment["pnl_change"])
                funding_payments += 1

    account = engine.generate_account_report(venue=VENUE)
    account_pnl = _amount(account["total"].iloc[-1]) - _amount(account["total"].iloc[0])
    return {
        "round_trips": len(fills) // 2,
        "entries": strategy.entries,
        "exits": strategy.exits,
        "funding_payments": funding_payments,
        "price_pnl": price_pnl,
        "funding_pnl": funding_pnl,
        "fees": fees,
        "carry_pnl": funding_pnl - fees,
        "net_pnl": price_pnl + funding_pnl - fees,
        "account_pnl": account_pnl,
    }


def format_summary(result: dict, starting_balance: Decimal = STARTING_BALANCE) -> str:
    def money(x: Decimal) -> str:
        return f"{x:>12,.2f} USDT"

    net = result["net_pnl"]
    lines = [
        f"round trips     : {result['round_trips']} ({result['entries']} entries, {result['exits']} exits)",
        f"funding payments : {result['funding_payments']} while short",
        f"perp price PnL   : {money(result['price_pnl'])}   (directional: no spot hedge)",
        f"funding PnL      : {money(result['funding_pnl'])}",
        f"fees             : {money(-result['fees'])}",
        f"carry (fund-fees): {money(result['carry_pnl'])}   <- what the strategy is built to earn",
        f"net PnL          : {money(net)}   ({net / starting_balance:.2%} of {starting_balance:,} USDT start)",
        f"check            : engine balance change {money(result['account_pnl'])}"
        f" vs net PnL {money(result['net_pnl'])}",
    ]
    return "\n".join(lines)


# (enter_apr, exit_apr) pairs for --sweep. The last one never exits: always short, a single round trip.
SWEEP = [("0.08", "0.03"), ("0.10", "0.05"), ("0.05", "0.00"), ("0.00", "-0.10"), ("-1", "-1")]


def format_sweep(rows: list) -> str:
    header = f"{'enter':>6} {'exit':>6} {'trips':>6} {'payments':>9} {'price':>9} {'funding':>9} {'fees':>8} {'carry':>9}"
    lines = [header]
    for enter, exit_, r in rows:
        lines.append(f"{enter:>6} {exit_:>6} {r['round_trips']:>6} {r['funding_payments']:>9} {r['price_pnl']:>9.1f} "
                     f"{r['funding_pnl']:>9.1f} {r['fees']:>8.1f} {r['carry_pnl']:>9.1f}")
    return "\n".join(lines)


def main(argv: Optional[list] = None) -> None:
    parser = argparse.ArgumentParser(description="Backtest the funding-carry strategy")
    parser.add_argument("--data", type=Path, default=DATA_DIR)
    parser.add_argument("--size", type=Decimal, default=Decimal("0.1"), help="BTC per trade")
    parser.add_argument("--enter-apr", type=Decimal, default=Decimal("0.08"))
    parser.add_argument("--exit-apr", type=Decimal, default=Decimal("0.03"))
    parser.add_argument("--reports", action="store_true", help="print fills, positions, account reports")
    parser.add_argument("--sweep", action="store_true", help="compare several enter/exit thresholds")
    args = parser.parse_args(argv)

    instrument, bars, funding = load_binance_btc(args.data)
    if args.sweep:
        rows = [(e, x, run_backtest(instrument, bars, funding, args.size, Decimal(e), Decimal(x))) for e, x in SWEEP]
        print(f"BTCUSDT-PERP, {len(bars)} hourly bars, {len(funding)} funding prints, {args.size} BTC; PnL in USDT")
        print(format_sweep(rows))
        return
    result = run_backtest(instrument, bars, funding, args.size, args.enter_apr, args.exit_apr, args.reports)
    print(f"\nBTCUSDT-PERP, {len(bars)} hourly bars, {len(funding)} funding prints, "
          f"enter > {args.enter_apr:.0%} APR, exit < {args.exit_apr:.0%} APR, {args.size} BTC")
    print(format_summary(result))


if __name__ == "__main__":
    main()
