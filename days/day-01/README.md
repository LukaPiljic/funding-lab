# Day 1 — Tue 24 Nov: Trading basics and perp mechanics

**Goal:** Compute PnL, leverage and a liquidation price

## Repo deliverables

- [x] `funding_lab/position.py`
- [x] `tests/test_position.py`

## Notes

- A **perpetual future** is a derivative with no expiry. Instead of converging to spot at expiry, it is pulled towards the index price by periodic funding payments (Day 2).
- `Position(side, size, entry_price, leverage)` models one isolated-margin position. All inputs are `Decimal`: binary floats cannot store values like 0.1 exactly, so money math drifts.
- **PnL**: long = `size × (exit − entry)`, short = `size × (entry − exit)`.
- **Margin** = notional / leverage. At 5× on a $10,000 position, $2,000 is posted.
- **Liquidation price** (fees ignored): the price at which the loss equals margin minus the maintenance amount.
  - long: `entry × (1 − 1/leverage + maintenance)`
  - short: `entry × (1 + 1/leverage − maintenance)`
  - A 5× short at $100,000 with 0.5% maintenance liquidates at **$119,500**. Higher leverage puts the liquidation price closer to entry. This number is what makes the basis trade risky on Day 3.
