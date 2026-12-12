"""Funding carry strategy (NautilusTrader 2.x): short the perp while funding is high.

This is the perpetual leg of a cash-and-carry (basis) trade. Hedging it with long spot would
cancel the price risk; this backtest has no spot leg, so the perp's price PnL is directional
and the number to look at is funding PnL minus fees (see run_backtest.py).

Rules (thresholds are simple APRs, see carry_logic.annualise)
- Flat and the last *settled* funding rate annualises above `enter_apr`: sell `trade_size`.
- Short and it annualises below `exit_apr`: close the position.

No look-ahead: when an update arrives, its rate is about to settle, so it is not used yet. The
strategy decides on the rate of the previous update (already settled) and the position is in
place for the next settlement. The backtest exchange pays or charges the funding itself
(see data_loaders.funding_updates), so the strategy keeps no funding accounts of its own.
"""
from decimal import Decimal
from typing import Optional

from nautilus_trader.config import StrategyConfig
from nautilus_trader.model import BarType, FundingRateUpdate, InstrumentId, OrderSide
from nautilus_trader.trading import Strategy

from strategies.carry_logic import Action, annualise, decide


class FundingCarryConfig(StrategyConfig):
    def __init__(
        self,
        *,
        instrument_id: InstrumentId,
        bar_type: BarType,
        trade_size: Decimal,
        enter_apr: Decimal,
        exit_apr: Decimal,
        interval_minutes: int = 480,
        **_kwargs,
    ) -> None:
        super().__init__()
        self.instrument_id = instrument_id
        self.bar_type = bar_type
        self.trade_size = trade_size
        self.enter_apr = enter_apr
        self.exit_apr = exit_apr
        self.interval_minutes = interval_minutes  # used when an update carries no interval of its own


class FundingCarry(Strategy):
    def __init__(self, config: FundingCarryConfig) -> None:
        super().__init__(config)
        self.instrument = None
        self.settled_rate: Optional[Decimal] = None  # rate of the previous update, already settled
        self.settled_interval: Optional[int] = None
        self.entries = 0
        self.exits = 0

    def on_start(self) -> None:
        self.instrument = self.cache.instrument(self.config.instrument_id)
        if self.instrument is None:
            self.log.error(f"Could not find instrument {self.config.instrument_id}")
            self.stop()
            return
        # The simulated exchange fills market orders against bars and needs a price to settle funding.
        self.subscribe_bars(self.config.bar_type)
        self.subscribe_funding_rates(self.config.instrument_id)

    def on_funding_rate(self, funding_rate: FundingRateUpdate) -> None:
        previous, interval = self.settled_rate, self.settled_interval
        self.settled_rate = funding_rate.rate
        self.settled_interval = funding_rate.interval or self.config.interval_minutes
        if previous is None:
            return

        in_position = bool(self.cache.positions_open(instrument_id=self.config.instrument_id))
        action = decide(in_position, annualise(previous, interval), self.config.enter_apr, self.config.exit_apr)

        if action is Action.ENTER:
            order = self.order_factory.market(
                instrument_id=self.config.instrument_id,
                order_side=OrderSide.SELL,
                quantity=self.instrument.make_qty(self.config.trade_size),
            )
            self.submit_order(order)
            self.entries += 1
        elif action is Action.EXIT:
            self.close_all_positions(self.config.instrument_id)
            self.exits += 1

    def on_stop(self) -> None:
        self.close_all_positions(self.config.instrument_id)
