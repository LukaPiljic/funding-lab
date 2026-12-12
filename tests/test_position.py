"""Day 1: test Position against hand-computed values (BTC perp at $100,000)."""
from decimal import Decimal

import pytest

from funding_lab.position import Position, Side

D = Decimal


def long_btc(leverage="5"):
    return Position(Side.LONG, D("0.1"), D("100000"), D(leverage))


def short_btc(leverage="5"):
    return Position(Side.SHORT, D("0.1"), D("100000"), D(leverage))


def test_notional_is_size_times_entry():
    assert long_btc().notional() == D("10000")


def test_margin_is_notional_over_leverage():
    assert long_btc("5").margin() == D("2000")
    assert long_btc("10").margin() == D("1000")


def test_long_gains_when_price_rises():
    assert long_btc().profit_and_loss(D("110000")) == D("1000")
    assert long_btc().profit_and_loss(D("90000")) == D("-1000")


def test_short_gains_when_price_falls():
    assert short_btc().profit_and_loss(D("90000")) == D("1000")
    assert short_btc().profit_and_loss(D("110000")) == D("-1000")


def test_pnl_is_zero_at_entry():
    assert long_btc().profit_and_loss(D("100000")) == 0
    assert short_btc().profit_and_loss(D("100000")) == 0


def test_short_5x_liquidates_at_119500():
    # 100000 * (1 + 1/5 - 0.005) = 119500: the basis-trade trap from Day 3
    assert short_btc("5").liquidation_price(D("0.005")) == D("119500")


def test_long_5x_liquidates_at_80500():
    # 100000 * (1 - 1/5 + 0.005) = 80500
    assert long_btc("5").liquidation_price(D("0.005")) == D("80500")


def test_loss_at_liquidation_equals_margin_minus_maintenance():
    pos = short_btc("5")
    mm = D("0.005")
    loss = -pos.profit_and_loss(pos.liquidation_price(mm))
    assert loss == pos.margin() - mm * pos.notional()


def test_higher_leverage_liquidates_closer_to_entry():
    low = short_btc("2").liquidation_price(D("0.005"))
    high = short_btc("10").liquidation_price(D("0.005"))
    assert D("100000") < high < low


def test_decimal_keeps_money_math_exact():
    pos = Position(Side.LONG, D("0.1"), D("0.3"), D("1"))
    assert pos.notional() == D("0.03")  # exact, no binary-float residue


@pytest.mark.parametrize("field", ["size", "entry_price", "leverage"])
def test_rejects_floats(field):
    args = {"size": D("0.1"), "entry_price": D("100000"), "leverage": D("5")}
    args[field] = 0.1
    with pytest.raises(TypeError):
        Position(Side.LONG, **args)


@pytest.mark.parametrize("field", ["size", "entry_price", "leverage"])
@pytest.mark.parametrize("bad", ["0", "-1"])
def test_rejects_non_positive(field, bad):
    args = {"size": D("0.1"), "entry_price": D("100000"), "leverage": D("5")}
    args[field] = D(bad)
    with pytest.raises(ValueError):
        Position(Side.LONG, **args)


def test_rejects_non_side():
    with pytest.raises(TypeError):
        Position("long", D("0.1"), D("100000"), D("5"))
