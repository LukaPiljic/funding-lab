# Day 10 — Thu 3 Dec: Final review

**Goal:** Run the repo once; README and charts ready

## Repo deliverables

- [x] (no new code)

## Notes

Final review, run from a clean export of the committed tree in a brand-new environment, following the README exactly:

- `pip install -r requirements.txt`, then `pytest`: 165 passed, 3 skipped before any data exists (the two Nautilus-only files and the real-data rolling test skip themselves).
- `python -m funding_lab.fetch --coins BTC ETH --klines`, `python -m funding_lab.analysis`, `python -m funding_lab.ou`: all run; with data present `pytest` gives 166 passed, 2 skipped.
- Nautilus environment from `requirements-nautilus.txt` on Python 3.14: all 182 tests pass, `python -m strategies.run_backtest` and `--sweep` run, and the engine's balance change equals price PnL + funding − fees.
- A re-fetched window (12 Dec 2025 → 12 Dec 2026, about 50 of 52 weeks shared with the original) shifts the headline numbers slightly (Binance BTC mean 3.50% APR instead of 3.48%) but not the conclusions, which is why the README labels its figures as a snapshot.
- The review also caught that bare `pytest` (what the README and CI use) could not import the packages in a clean checkout, although `python -m pytest` could; `pytest.ini` fixes it.
- No `TODO` is left in any tracked Python or Markdown file.
