"""Day 4/5: swap cash flows, discounting and pricing against hand-computed values.

Shared example: notional 1,000,000, fixed 5%, semi-annual (tau = 0.5), three periods,
discount factors [0.98, 0.96, 0.94].
"""
from decimal import Decimal

import pytest

from funding_lab.swap import (
    Swap,
    SwapSide,
    annuity,
    discount_factors_from_zero_rates,
    forward_rates,
    par_swap_rate,
    pv,
)

D = Decimal
TAU = D("0.5")
DFS = [D("0.98"), D("0.96"), D("0.94")]


def swap(side=SwapSide.PAYER, fixed="0.05", notional="1000000"):
    return Swap(notional=D(notional), fixed_rate=D(fixed), period_fraction=TAU, side=side)


# ---- cash flows -------------------------------------------------------------

def test_payer_cashflows():
    # floating - fixed = -1%, +1%, +2%; times notional 1,000,000 x tau 0.5
    flows = swap().cashflows([D("0.04"), D("0.06"), D("0.07")])
    assert flows == [D("-5000"), D("5000"), D("10000")]


def test_receiver_cashflows_are_the_negative():
    floating = [D("0.04"), D("0.06"), D("0.07")]
    payer = swap(SwapSide.PAYER).cashflows(floating)
    receiver = swap(SwapSide.RECEIVER).cashflows(floating)
    assert [p + r for p, r in zip(payer, receiver)] == [0, 0, 0]


def test_cashflow_is_zero_when_floating_equals_fixed():
    assert swap().cashflows([D("0.05")] * 3) == [0, 0, 0]


# ---- discounting ------------------------------------------------------------

def test_pv_discounts_each_cashflow():
    # 100 * 0.95 + 100 * 0.90 = 185
    assert pv([D("100"), D("100")], [D("0.95"), D("0.90")]) == D("185")


def test_pv_rejects_length_mismatch():
    with pytest.raises(ValueError):
        pv([D("1")], [D("0.9"), D("0.8")])


def test_annuity():
    # tau * sum(DF) = 0.5 * (0.98 + 0.96 + 0.94) = 1.44
    assert annuity(TAU, DFS) == D("1.44")


def test_par_swap_rate():
    # (1 - DF_n) / annuity = 0.06 / 1.44
    assert par_swap_rate(DFS, TAU) == pytest.approx(D("0.06") / D("1.44"), abs=D("1e-20"))


def test_forward_rates_from_discount_factors():
    # f_i = (DF_{i-1} / DF_i - 1) / tau, with DF_0 = 1
    fwd = forward_rates(DFS, TAU)
    assert fwd[0] == pytest.approx((1 / D("0.98") - 1) / TAU, abs=D("1e-20"))
    assert fwd[2] == pytest.approx((D("0.96") / D("0.94") - 1) / TAU, abs=D("1e-20"))


# ---- valuation --------------------------------------------------------------

def test_payer_value_off_market():
    # N * ((1 - DF_n) - fixed * annuity) = 1,000,000 * (0.06 - 0.05 * 1.44) = -12,000
    assert swap(SwapSide.PAYER).value(DFS) == D("-12000")


def test_receiver_value_is_mirror_image():
    assert swap(SwapSide.RECEIVER).value(DFS) == D("12000")


def test_swap_at_par_rate_is_worth_zero():
    par = par_swap_rate(DFS, TAU)
    at_par = Swap(D("1000000"), par, TAU, SwapSide.PAYER)
    assert abs(at_par.value(DFS)) < D("1e-15")


def test_value_equals_pv_of_forward_implied_cashflows():
    s = swap()
    flows = s.cashflows(forward_rates(DFS, TAU))
    assert pv(flows, DFS) == pytest.approx(s.value(DFS), abs=D("1e-15"))


# ---- DV01 -------------------------------------------------------------------

TIMES = [D("0.5"), D("1.0"), D("1.5"), D("2.0")]
ZEROS = [D("0.04")] * 4


def test_discount_factors_from_zero_rates():
    # exp(-0.04 * 0.5) = 0.980198..., exp(-0.04 * 2) = 0.923116...
    dfs = discount_factors_from_zero_rates(ZEROS, TIMES)
    assert dfs[0] == pytest.approx(D("0.9801986733"), abs=D("1e-9"))
    assert dfs[3] == pytest.approx(D("0.9231163464"), abs=D("1e-9"))


def test_dv01_payer_gains_when_rates_rise():
    s = Swap(D("1000000"), D("0.04"), TAU, SwapSide.PAYER)
    assert s.dv01(ZEROS, TIMES) > 0


def test_dv01_receiver_is_negative_of_payer():
    payer = Swap(D("1000000"), D("0.04"), TAU, SwapSide.PAYER).dv01(ZEROS, TIMES)
    receiver = Swap(D("1000000"), D("0.04"), TAU, SwapSide.RECEIVER).dv01(ZEROS, TIMES)
    assert receiver == pytest.approx(-payer, abs=D("1e-9"))


def test_dv01_magnitude_for_two_year_swap():
    # dValue/dz * 1bp = N * 1bp * (t_n * DF_n + K * sum(tau * t_i * DF_i))
    #   = 100 * (2 * 0.92312 + 0.04 * 0.5 * 4.7098) = 100 * 1.9400 = 194.0
    dv01 = Swap(D("1000000"), D("0.04"), TAU, SwapSide.PAYER).dv01(ZEROS, TIMES)
    assert dv01 == pytest.approx(D("194.0"), abs=D("0.1"))


# ---- validation -------------------------------------------------------------

def test_rejects_float_inputs():
    with pytest.raises(TypeError):
        Swap(1_000_000.0, D("0.05"), TAU, SwapSide.PAYER)


@pytest.mark.parametrize("notional, tau", [("0", "0.5"), ("-1", "0.5"), ("1000", "0")])
def test_rejects_non_positive_notional_or_period(notional, tau):
    with pytest.raises(ValueError):
        Swap(D(notional), D("0.05"), D(tau), SwapSide.PAYER)


def test_rejects_non_side():
    with pytest.raises(TypeError):
        Swap(D("1000"), D("0.05"), TAU, "payer")


def test_cashflows_reject_empty_floating_rates():
    with pytest.raises(ValueError):
        swap().cashflows([])


def test_annuity_rejects_empty_discount_factors():
    with pytest.raises(ValueError):
        annuity(TAU, [])


def test_dv01_rejects_length_mismatch():
    with pytest.raises(ValueError):
        swap().dv01([D("0.04")], TIMES)
