# Day 6 — Sun 29 Nov: Nautilus I: concepts and first backtest

**Goal:** Draw the architecture; run the quickstart

## Repo deliverables

- [x] Python 3.13+ venv with `nautilus_trader` (`requirements-nautilus.txt`, pinned to `2.0.0rc10`)

## Notes

- **Environment**: `nautilus_trader` 2.x needs Python 3.13–3.15 and is a pre-release. PyPI's stable 1.x line has a different Python API, so the version is pinned. Create it with `uv venv --python 3.14 .venv-nautilus`, then install `requirements-nautilus.txt`.
- **Architecture, in one picture**: market data enters a `DataEngine`; strategies (and other actors) subscribe through the `MessageBus` and receive `on_bar`, `on_funding_rate` and so on. Orders go strategy → `RiskEngine` → `ExecutionEngine` → venue (in a backtest, a simulated exchange). Fills come back the same way, update the `Cache` (instruments, orders, positions, accounts) and the `Portfolio`.
- **Two ways to run a backtest**: the high-level `BacktestNode` driven by configs, and the low-level `BacktestEngine` (add venue, instrument, data, strategy by hand, then `run()`). This repo uses the low-level engine in `strategies/run_backtest.py`.
- **v2 imports** differ from 1.x: `from nautilus_trader.model import ...`, `from nautilus_trader.config import StrategyConfig`, `from nautilus_trader.trading import Strategy`. A custom config declares keyword-only `__init__` arguments, accepts `**_kwargs` and calls `super().__init__()` with no arguments.
