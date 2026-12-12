# Day 7 — Mon 30 Nov: Nautilus II: own funding strategy

**Goal:** Backtest a strategy that reacts to funding updates

## Repo deliverables

- [x] `funding_lab/fetch.py` — `fetch_binance_klines`, `klines_frame` (`--klines` flag)
- [x] `strategies/carry_logic.py` — enter/exit decision, no Nautilus needed
- [x] `strategies/data_loaders.py`
- [x] `strategies/funding_carry.py`
- [x] `strategies/run_backtest.py`
- [x] `tests/test_carry_logic.py`, `tests/test_data_loaders.py`, `tests/test_backtest.py`

## Notes

- **The strategy**: short the BTCUSDT perp when the last *settled* funding rate annualises above `enter_apr`; close when it falls below `exit_apr`. It decides on the previous update's rate, never on the print that is about to settle.
- **Funding is settled by the engine, not by the strategy.** The first plan was to book funding payments inside the strategy, because a `FundingRateUpdate` looks like reference data. In `nautilus_trader` 2.0.0rc10 the simulated exchange settles funding itself, but only at a boundary: when the update carries `next_funding_ns`, or when `ts_event` lands exactly on the interval. Binance timestamps carry a few milliseconds of jitter, so only some prints landed on the boundary and the engine paid 110 USDT where the full year was worth 187.5. The loader now rounds each print to its clean 8h boundary and sets `next_funding_ns`, so every print settles. This was caught because the summary is reconciled against the engine's own account balance.
- **Netting reuses one position.** On a NETTING venue the cache holds only the current position; earlier cycles survive only as snapshots in the positions report. The summary therefore builds price PnL and fees from the fills, and funding PnL from the `FUNDING` adjustments on the positions report.
- **Tests** run the real engine on synthetic flat-price data where every number can be worked out by hand: a 0.1 BTC short at $100,000 earns 0.1 × 100,000 × 0.0003 = 3.00 USDT per print, and each taker fill costs 5.00 USDT.
- **Result** on the downloaded year: threshold timing loses to fees (carry −234 USDT for the default rule against +260 USDT for staying short all year). See the README table.
