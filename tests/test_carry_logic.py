"""Day 7: the pure decision logic of the funding-carry strategy (no Nautilus needed)."""
from decimal import Decimal

import pytest

from strategies.carry_logic import Action, annualise, decide

D = Decimal


# ---- annualise ----------------------------------------------------------------

def test_annualise_binance_8h_baseline():
    # 0.01% per 8h (480 minutes) = 10.95% APR
    assert annualise(D("0.0001"), 480) == D("0.1095")


def test_annualise_hyperliquid_hourly():
    assert annualise(D("0.0000125"), 60) == D("0.1095")


def test_annualise_negative_rate():
    assert annualise(D("-0.0001"), 480) == D("-0.1095")


@pytest.mark.parametrize("minutes", [0, -480])
def test_annualise_rejects_non_positive_interval(minutes):
    with pytest.raises(ValueError):
        annualise(D("0.0001"), minutes)


# ---- decide (enter above enter_apr, exit below exit_apr, hold in between) ------

ENTER, EXIT = D("0.15"), D("0.05")


def test_enters_when_flat_and_apr_above_threshold():
    assert decide(False, D("0.20"), ENTER, EXIT) is Action.ENTER


def test_holds_when_flat_and_apr_not_high_enough():
    assert decide(False, D("0.15"), ENTER, EXIT) is Action.HOLD  # must be strictly above
    assert decide(False, D("0.10"), ENTER, EXIT) is Action.HOLD


def test_exits_when_in_position_and_apr_below_exit():
    assert decide(True, D("0.02"), ENTER, EXIT) is Action.EXIT


def test_holds_inside_the_hysteresis_band_whichever_side_we_are_on():
    assert decide(True, D("0.10"), ENTER, EXIT) is Action.HOLD
    assert decide(False, D("0.10"), ENTER, EXIT) is Action.HOLD


def test_holds_when_in_position_and_apr_still_high():
    assert decide(True, D("0.30"), ENTER, EXIT) is Action.HOLD
    assert decide(True, D("0.05"), ENTER, EXIT) is Action.HOLD  # exit needs strictly below


def test_negative_funding_forces_exit():
    assert decide(True, D("-0.10"), ENTER, EXIT) is Action.EXIT


def test_decide_rejects_exit_above_enter():
    with pytest.raises(ValueError):
        decide(False, D("0.2"), D("0.05"), D("0.15"))
