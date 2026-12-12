"""Decision logic of the funding-carry strategy, with no Nautilus dependency.

Kept apart from funding_carry.py so it can be unit-tested on the core Python environment.
Everything is Decimal, like the rest of funding_lab.
"""
from decimal import Decimal
from enum import Enum

from funding_lab.funding import to_apr


class Action(Enum):
    ENTER = "enter"
    EXIT = "exit"
    HOLD = "hold"


def annualise(rate: Decimal, interval_minutes: int) -> Decimal:
    """Simple APR of a funding rate paid every `interval_minutes` (480 for Binance, 60 for Hyperliquid)."""
    if interval_minutes <= 0:
        raise ValueError(f"interval_minutes must be positive, got {interval_minutes}")
    return to_apr(rate, Decimal(interval_minutes) / 60)


def decide(in_position: bool, apr: Decimal, enter_apr: Decimal, exit_apr: Decimal) -> Action:
    """Enter when flat and funding is strictly above enter_apr; exit when in a position and it
    is strictly below exit_apr; otherwise hold.

    exit_apr <= enter_apr leaves a dead band in between, so the strategy does not flip in and
    out (and pay fees each time) when funding hovers around a single threshold.
    """
    if exit_apr > enter_apr:
        raise ValueError(f"exit_apr ({exit_apr}) must not be above enter_apr ({enter_apr})")
    if not in_position and apr > enter_apr:
        return Action.ENTER
    if in_position and apr < exit_apr:
        return Action.EXIT
    return Action.HOLD
