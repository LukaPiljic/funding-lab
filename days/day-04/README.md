# Day 4 — Fri 27 Nov: Interest rates and swaps I

**Goal:** Discount a cash flow; write out every payment of a swap

## Repo deliverables

- [x] `funding_lab/swap.py` — `Swap`, `SwapSide`, `pv`
- [x] `tests/test_swap.py`

## Notes

- **Discounting**: a cash flow `C` paid at `t` is worth `C × DF(t)` today. With a continuously compounded zero rate `z`, `DF = exp(−z·t)` (`discount_factors_from_zero_rates`). `pv()` sums the discounted flows.
- **A swap** trades a fixed rate for a floating one on a notional. The **payer** pays fixed and receives floating; the **receiver** does the opposite.
- **Cash flow per period** (payer's view): `notional × τ × (floating − fixed)`, where `τ` is the period length in years. `Swap.cashflows()` writes out every payment. The receiver's flows are the exact negative, so the two sides always net to zero.
- Worked example (in `test_swap.py`): notional 1,000,000, fixed 5%, semi-annual, floating 4% / 6% / 7% → payer flows −5,000 / +5,000 / +10,000.
- **Funding as a floating leg**: a perp's funding payment stream is a floating rate that resets every 8h (Binance) or every hour (Hyperliquid). Someone paying a fixed APR against it holds exactly this payoff.
