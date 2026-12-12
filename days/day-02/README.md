# Day 2 — Wed 25 Nov: Funding rates I: the formula

**Goal:** Compute a funding payment on Binance and Hyperliquid

## Repo deliverables

- [x] `funding_lab/funding.py`
- [x] `tests/test_funding.py`

## Notes

- **Premium index** (Binance): `P = (max(0, ImpactBid − Index) − max(0, Index − ImpactAsk)) / Index`. Positive when the perp trades rich to the index, negative when cheap, zero when the index sits between the impact prices.
- **Funding rate** per interval: `F = P + clamp(I − P, −0.05%, +0.05%)` with interest `I = 0.01%`. Any premium in `[−0.04%, +0.06%]` gives exactly `F = 0.01%` per 8h, which is the "baseline" the data analysis keeps referring to.
- **Payment** = `size × mark price × rate`. Positive rate → longs pay shorts. `payment()` returns a signed amount from the holder's point of view.
- **Hyperliquid** computes an 8-hour rate but pays 1/8 of it every hour, capped at 4% per hour (`hyperliquid_hourly_rate`).
- **Annualising**: simple `rate × periods/year` (`to_apr`: ×1,095 for 8h, ×8,760 for 1h) or compounded (`to_apy`). 0.01% per 8h is 10.95% APR.
- **Time-weighted average** (`time_weighted_average`): premium samples are a step function; an optional `max_gap` stops a stale sample from being carried across an outage.
- Everything is `Decimal`, like `Position` on Day 1.
