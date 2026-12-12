# funding-lab

Python tools to study perpetual-futures **funding rates** (Binance vs Hyperliquid), price interest-rate and funding **swaps**, and backtest a funding-carry strategy in [NautilusTrader](https://nautilustrader.io).

## How to run

```bash
pip install -r requirements.txt          # core analysis, Python 3.12+
python -m funding_lab.fetch              # download 365 days of funding history to data/ (BTC, ETH)
python -m funding_lab.analysis           # summary tables and charts in charts/
pytest                                   # offline; the Nautilus tests skip themselves if it is not installed
```

More commands:

```bash
python -m funding_lab.ou                 # mean-reversion fit and fair implied APR

# Nautilus backtest: needs Python 3.13+ and a pinned 2.x pre-release
uv venv --python 3.14 .venv-nautilus
uv pip install --python .venv-nautilus/bin/python -r requirements-nautilus.txt
python -m funding_lab.fetch --coins BTC --klines     # also downloads hourly price bars
.venv-nautilus/bin/python -m strategies.run_backtest           # one backtest
.venv-nautilus/bin/python -m strategies.run_backtest --sweep   # several thresholds
.venv-nautilus/bin/python -m pytest                            # everything, including the backtest tests
```

Numbers below are a snapshot of **26 Nov 2025 → 26 Nov 2026**. `fetch` always downloads the *last* 365 days, so a fresh run gives somewhat different figures.

## Findings

1. **It was a quiet, bearish year, and Binance funding barely left the floor.** BTC fell from about $87k to $61k. Binance BTC funding averaged **3.48% APR** and never rose above the 0.01%-per-8h baseline (max exactly 10.95% APR). ETH averaged 2.33%. A textbook basis trade at 5× therefore earned about 2.9% on capital, not the 9.1% the formula suggests at baseline.
2. **Hyperliquid pays more but is much noisier.** BTC averaged **5.65% APR** with hourly extremes from −61% to +79%, and sat at its baseline in 47% of hours (Binance: 9% of periods). The Hyperliquid − Binance spread averaged **+2.17% APR** and was positive in **71%** of 8h blocks (ETH: +3.70%, 79%). That is the cross-venue trade, and it is thin before fees.
3. **Funding mean-reverts within days.** An AR(1) fit on daily funding gives a half-life of **2.4 days** for Binance BTC (1.6 for Hyperliquid BTC, 1.2 and 1.9 for ETH). Fair 30- and 90-day implied APRs stay within a few tenths of a percent of the long-run level (Binance BTC: 3.50% and 3.52% against 3.53%).
4. **Timing the carry with a threshold rule lost to fees.** The backtest shorts the BTC perp when the last settled funding rate annualises above a threshold. Its price PnL is directional (BTC fell, so a short gained; ignore it). On the carry itself, the default rule (enter above 8% APR, exit below 3%) collected 187.5 USDT of funding and paid 421.7 USDT of taker fees over 54 round trips: **−234 USDT**. Staying short for the whole year collected 267.1 and paid 7.6: **+260 USDT**.

| enter / exit APR | round trips | funding paid to the short | fees | carry (funding − fees) |
|---|---|---|---|---|
| 8% / 3% (default) | 54 | 187.5 | 421.7 | −234.2 |
| 10% / 5% | 44 | 108.8 | 343.3 | −234.4 |
| 5% / 0% | 50 | 272.1 | 386.7 | −114.7 |
| 0% / −10% | 7 | 282.2 | 51.4 | +230.8 |
| always short | 1 | 267.1 | 7.6 | +259.6 |

0.1 BTC per trade, 10,000 USDT start, PnL in USDT. Reproduce with `python -m strategies.run_backtest --sweep`. The picture is not specific to this window: re-running on 12 Dec 2025 → 12 Dec 2026 gives −237.0 carry for the default rule and +257.0 for always short.

## Charts

![BTC funding APR, Binance vs Hyperliquid](charts/funding_apr_btc.png)
![BTC funding spread, Hyperliquid minus Binance](charts/spread_btc.png)

ETH versions are in `charts/`.

## What the backtest does and does not model

- It is only the **perp leg** of a basis trade. With no spot hedge the price PnL is directional, so judge the strategy on funding minus fees.
- Binance USD-M fees are assumed at 0.02% maker and 0.05% taker (base tier, not checked against today's schedule). All orders are market orders against hourly bars. There is no slippage and no liquidation modelling.
- Nautilus 2.0.0rc10's simulated exchange settles funding itself when a `FundingRateUpdate` carries `next_funding_ns`. The loader rounds each print to its clean 8h boundary and shows it to the strategy one second early. The strategy decides on the *previous* settled rate, so it never trades on the print that is about to settle. That one-second lead is a simplification: live you would only see an estimate of the rate that early.
- The summary reconciles: engine balance change = price PnL + funding − fees (tested).

## Next steps

- Add the spot leg, so the backtest measures the hedged basis trade rather than only its perp side.
- Use maker orders and a minimum holding time to cut the churn that costs the default rule its edge.
- Run the backtest on Hyperliquid's hourly funding and on the cross-venue spread.
- Compare `ou.fair_implied_apr` with quoted implied APRs on a funding-swap market.

## Layout

| Path | What | Day |
|------|------|-----|
| `funding_lab/position.py` | Position: PnL, margin, liquidation price | 1 |
| `funding_lab/funding.py` | Premium index, funding rate, payments, APR | 2 |
| `funding_lab/fetch.py` | Download funding history and hourly klines (Binance, Hyperliquid) | 3, 7 |
| `funding_lab/analysis.py` | Funding statistics, spreads, charts | 3 |
| `funding_lab/swap.py` | Interest rate swap cash flows, par rate, value, DV01 | 4, 5 |
| `funding_lab/ou.py` | AR(1) / mean-reversion fit, fair implied APR | 5 |
| `strategies/carry_logic.py` | Enter/exit decision (no Nautilus needed) | 7 |
| `strategies/data_loaders.py` | Instrument, bars and funding updates for Nautilus | 7 |
| `strategies/funding_carry.py` | The Nautilus strategy | 7 |
| `strategies/run_backtest.py` | Backtest runner, PnL split, threshold sweep | 7 |
| `funding_lab/orderbook.py` | L2 order book with impact price | 8 |
| `funding_lab/rolling.py` | Welford stats, rolling z-score | 8 |
| `tests/` | pytest | all |
| `days/` | Daily build log | all |

Nautilus-dependent tests skip themselves when `nautilus_trader` is not installed.
