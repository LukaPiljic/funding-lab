# Day 5 — Sat 28 Nov: Swaps II: pricing, Boros, market making

**Goal:** Price a swap; explain long and short YU; inventory risk

## Repo deliverables

- [x] `funding_lab/swap.py` — `annuity`, `par_swap_rate`, `forward_rates`, `Swap.value`, `Swap.dv01`
- [x] `funding_lab/ou.py` — AR(1) / OU fit and fair implied APR
- [x] `tests/test_swap.py`, `tests/test_ou.py`

## Notes

### Pricing

- **Annuity** `A = τ × ΣDF_i`: the PV of receiving 1 per year, every period.
- **Par swap rate** `(1 − DF_n) / A`: the fixed rate that makes the swap worth zero today.
- **Value of an existing swap** (payer): `N × ((1 − DF_n) − fixed × A)`. The floating leg is worth `N × (1 − DF_n)` because forward-implied floating flows telescope; `test_value_equals_pv_of_forward_implied_cashflows` checks this against `forward_rates()`.
- **DV01**: change in value for a +1bp parallel shift of the zero curve (`Swap.dv01`). A payer gains when rates rise, a receiver loses, and a 2-year 1,000,000 swap at 4% moves about 194 per bp.

### Boros / yield units (YU), mapped onto the code

- A funding-rate swap market quotes an **implied APR**: the fixed rate that makes the swap fair. That is the `par_swap_rate` idea with the realised funding rate as the floating leg.
- **Long YU** ≈ receive the floating funding rate and pay the fixed implied APR (the swap *payer* in this repo's convention: you profit if realised funding ends up above the implied APR). **Short YU** is the opposite side.
- **Market-maker inventory risk**: quoting both sides leaves a net position in rates. Its sensitivity to a parallel shift is DV01; for funding it also carries a mean-reverting floating leg, which is why the OU fit below matters for quoting a fair APR.

### Mean reversion of funding (`ou.py`)

- Fit an AR(1) `x_t = c + φ·x_{t−1} + ε` to daily-average funding, then convert to OU parameters: speed `a = −ln φ`, long-run level `b = c/(1 − φ)`, half-life `ln 2 / a`.
- **Fair implied APR** over a horizon `H` days: the expected average of the OU path from today's level, `b + (x0 − b)(1 − e^{−aH})/(aH)`, annualised. Compare it with what the market quotes for the same tenor to see whether fixed or floating looks cheap.
- Results for BTC and ETH on the Day 3 data are in the top-level README.
