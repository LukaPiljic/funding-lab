# Day 8 — Tue 1 Dec: Software engineering for trading infra

**Goal:** Whiteboard a trading system; code an order book

## Repo deliverables

- [x] `funding_lab/orderbook.py`
- [x] `funding_lab/rolling.py`
- [x] `tests/test_orderbook.py`
- [x] `tests/test_rolling.py`

## Notes

### Order book

- Each side keeps a dict (`price → size`) and a sorted list of prices (`bisect`), so the best bid and ask are always at the end of a list.
- Complexity: best bid/ask, spread and mid are O(1); updating an existing level is O(1); adding or deleting a level is O(n) because of the list shift (a heap or tree makes it O(log n)); `impact_price` is O(k) in the levels it walks.
- `impact_price` is a volume-weighted average over the levels a market order consumes. It raises when the book is too thin, and a crossed book raises on `spread()` and `mid()`.
- Worked example (in the tests): asks 0.3 @ 100.0 and 0.4 @ 100.5, buying 0.5 pays (30 + 20.1) / 0.5 = 100.2.
- The optional Rust version with a `BTreeMap` was not built.

### Rolling statistics

- **Welford's algorithm** keeps a running mean and variance in O(1) per value and does not lose precision when the mean is large compared with the spread (the naive `Σx² − n·mean²` form does).
- **Sliding window**: `Welford.remove` undoes an update, so a rolling window costs O(1) per new value. A constant window is detected by counting the run of equal values; at that point the statistics are rebuilt exactly, so rounding left over from earlier values cannot leak into the z-score, which is 0.0 for a constant window.
- Checked against numpy (10,000 random values), against pandas rolling z-scores on random data and on the real Binance BTC funding history, and for drift over 200,000 values.
