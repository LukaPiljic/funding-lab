"""Interest rate swaps: cash flows, discounting and pricing.

A plain-vanilla swap exchanges a fixed rate for a floating rate on a notional.
This is the structure behind Pendle/Boros-style "yield units": paying a fixed implied APR
against receiving the realised floating funding rate.

Conventions
- Everything is Decimal, like Position and funding.py. Rates are annual fractions (5% = 0.05).
- `period_fraction` (tau) is the length of one period in years (0.5 = semi-annual).
- Cash flows are from the holder's view: positive = received, negative = paid.
- The PAYER pays fixed and receives floating; the RECEIVER does the opposite.
- The curve is a list of discount factors, one per period end. DF_0 = 1 is implicit.
"""
import math
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import List, Sequence

ONE = Decimal(1)
ONE_BP = Decimal("0.0001")


class SwapSide(Enum):
    PAYER = "payer"        # pays fixed, receives floating
    RECEIVER = "receiver"  # receives fixed, pays floating


def _require_discount_factors(discount_factors: Sequence[Decimal]) -> None:
    if len(discount_factors) == 0:
        raise ValueError("need at least one discount factor")


def pv(cashflows: Sequence[Decimal], discount_factors: Sequence[Decimal]) -> Decimal:
    """Present value: sum of cash flow_i * DF_i."""
    if len(cashflows) != len(discount_factors):
        raise ValueError(
            f"need one discount factor per cash flow, got {len(cashflows)} and {len(discount_factors)}")
    return sum((c * df for c, df in zip(cashflows, discount_factors)), Decimal(0))


def annuity(period_fraction: Decimal, discount_factors: Sequence[Decimal]) -> Decimal:
    """PV of receiving 1 per year, paid every period: tau * sum(DF_i)."""
    _require_discount_factors(discount_factors)
    return period_fraction * sum(discount_factors, Decimal(0))


def par_swap_rate(discount_factors: Sequence[Decimal], period_fraction: Decimal) -> Decimal:
    """The fixed rate that makes the swap worth zero: (1 - DF_n) / annuity."""
    return (ONE - discount_factors[-1]) / annuity(period_fraction, discount_factors)


def forward_rates(discount_factors: Sequence[Decimal], period_fraction: Decimal) -> List[Decimal]:
    """Forward rate per period implied by the curve: (DF_{i-1} / DF_i - 1) / tau, with DF_0 = 1."""
    _require_discount_factors(discount_factors)
    previous = [ONE, *discount_factors[:-1]]
    return [(prev / df - ONE) / period_fraction for prev, df in zip(previous, discount_factors)]


def discount_factors_from_zero_rates(zero_rates: Sequence[Decimal], times: Sequence[Decimal]) -> List[Decimal]:
    """DF = exp(-z * t) for continuously compounded zero rates z at times t (in years).

    exp is the one place we leave Decimal arithmetic: it goes through float and back via str.
    """
    if len(zero_rates) != len(times):
        raise ValueError(f"need one zero rate per time, got {len(zero_rates)} and {len(times)}")
    return [Decimal(str(math.exp(-float(z) * float(t)))) for z, t in zip(zero_rates, times)]


@dataclass(frozen=True)
class Swap:
    notional: Decimal
    fixed_rate: Decimal
    period_fraction: Decimal
    side: SwapSide

    def __post_init__(self):
        for name in ("notional", "fixed_rate", "period_fraction"):
            if not isinstance(getattr(self, name), Decimal):
                raise TypeError(f"{name} must be a Decimal, e.g. Decimal('0.05'), "
                                f"not {type(getattr(self, name)).__name__}")
        if not isinstance(self.side, SwapSide):
            raise TypeError("side must be SwapSide.PAYER or SwapSide.RECEIVER")
        if self.notional <= 0:
            raise ValueError(f"notional must be positive, got {self.notional}")
        if self.period_fraction <= 0:
            raise ValueError(f"period_fraction must be positive, got {self.period_fraction}")

    @property
    def _sign(self) -> int:
        return 1 if self.side is SwapSide.PAYER else -1

    def cashflows(self, floating_rates: Sequence[Decimal]) -> List[Decimal]:
        """Net cash flow per period: sign * notional * tau * (floating - fixed)."""
        if len(floating_rates) == 0:
            raise ValueError("need at least one floating rate")
        scale = self._sign * self.notional * self.period_fraction
        return [scale * (rate - self.fixed_rate) for rate in floating_rates]

    def value(self, discount_factors: Sequence[Decimal]) -> Decimal:
        """Mark-to-market value, assuming the floating leg is projected off the same curve.

        The floating leg is worth N * (1 - DF_n), the fixed leg N * fixed * annuity,
        so a payer holds N * ((1 - DF_n) - fixed * annuity). No division, so it stays exact.
        """
        _require_discount_factors(discount_factors)
        floating_leg = self.notional * (ONE - discount_factors[-1])
        fixed_leg = self.notional * self.fixed_rate * annuity(self.period_fraction, discount_factors)
        return self._sign * (floating_leg - fixed_leg)

    def dv01(self, zero_rates: Sequence[Decimal], times: Sequence[Decimal]) -> Decimal:
        """Change in value for a +1bp parallel shift of the zero curve."""
        base = discount_factors_from_zero_rates(zero_rates, times)
        bumped = discount_factors_from_zero_rates([z + ONE_BP for z in zero_rates], times)
        return self.value(bumped) - self.value(base)
