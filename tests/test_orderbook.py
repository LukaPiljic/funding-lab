"""Day 8: L2 order book, checked on a small hand-computed book.

    asks   100.0 x 0.3     bids   99.5 x 0.2
           100.5 x 0.4            99.0 x 0.5
           101.0 x 1.0            98.0 x 1.0
"""
from decimal import Decimal

import pytest

from funding_lab.orderbook import BookSide, OrderBook, OrderSide

D = Decimal


@pytest.fixture
def book():
    b = OrderBook()
    for price, size in (("100.0", "0.3"), ("100.5", "0.4"), ("101.0", "1.0")):
        b.update(BookSide.ASK, D(price), D(size))
    for price, size in (("99.5", "0.2"), ("99.0", "0.5"), ("98.0", "1.0")):
        b.update(BookSide.BID, D(price), D(size))
    return b


# ---- top of book --------------------------------------------------------------

def test_best_bid_and_ask(book):
    assert book.best_bid() == D("99.5")
    assert book.best_ask() == D("100.0")


def test_spread_and_mid(book):
    assert book.spread() == D("0.5")
    assert book.mid() == D("99.75")


def test_levels_are_listed_best_first(book):
    assert book.levels(BookSide.BID) == [(D("99.5"), D("0.2")), (D("99.0"), D("0.5")), (D("98.0"), D("1.0"))]
    assert book.levels(BookSide.ASK)[0] == (D("100.0"), D("0.3"))
    assert [p for p, _ in book.levels(BookSide.ASK)] == [D("100.0"), D("100.5"), D("101.0")]


# ---- updates ------------------------------------------------------------------

def test_update_replaces_size_at_existing_level(book):
    book.update(BookSide.ASK, D("100.0"), D("0.9"))
    assert book.levels(BookSide.ASK)[0] == (D("100.0"), D("0.9"))
    assert len(book.levels(BookSide.ASK)) == 3


def test_size_zero_deletes_the_level(book):
    book.update(BookSide.ASK, D("100.0"), D("0"))
    assert book.best_ask() == D("100.5")
    assert len(book.levels(BookSide.ASK)) == 2


def test_deleting_the_best_bid_promotes_the_next(book):
    book.update(BookSide.BID, D("99.5"), D("0"))
    assert book.best_bid() == D("99.0")


def test_deleting_a_missing_level_is_a_noop(book):
    book.update(BookSide.BID, D("50"), D("0"))
    assert len(book.levels(BookSide.BID)) == 3


def test_new_better_level_becomes_best(book):
    book.update(BookSide.BID, D("99.9"), D("0.1"))
    assert book.best_bid() == D("99.9")
    book.update(BookSide.ASK, D("99.95"), D("0.1"))
    assert book.best_ask() == D("99.95")


def test_book_stays_sorted_after_random_updates():
    import random
    rng = random.Random(5)
    b = OrderBook()
    reference = {}
    for _ in range(2_000):
        price = D(rng.randint(1, 60))
        size = D(rng.choice([0, 0, 1, 2, 3]))
        b.update(BookSide.BID, price, size)
        if size == 0:
            reference.pop(price, None)
        else:
            reference[price] = size
    assert b.levels(BookSide.BID) == sorted(reference.items(), reverse=True)


# ---- impact price -------------------------------------------------------------

def test_buy_impact_price_walks_the_asks(book):
    # 0.3 @ 100.0 + 0.2 @ 100.5 = 30 + 20.1 = 50.1; / 0.5 = 100.2
    assert book.impact_price(OrderSide.BUY, D("0.5")) == D("100.2")


def test_sell_impact_price_walks_the_bids(book):
    # 0.2 @ 99.5 + 0.3 @ 99.0 = 19.9 + 29.7 = 49.6; / 0.5 = 99.2
    assert book.impact_price(OrderSide.SELL, D("0.5")) == D("99.2")


def test_impact_within_the_first_level_is_that_price(book):
    assert book.impact_price(OrderSide.BUY, D("0.1")) == D("100.0")


def test_impact_of_the_whole_side_is_its_vwap(book):
    # 30 + 40.2 + 101 = 171.2 over 1.7
    assert book.impact_price(OrderSide.BUY, D("1.7")) == D("171.2") / D("1.7")


def test_impact_price_is_never_better_than_the_touch(book):
    assert book.impact_price(OrderSide.BUY, D("1.0")) >= book.best_ask()
    assert book.impact_price(OrderSide.SELL, D("1.0")) <= book.best_bid()


def test_impact_beyond_available_depth_raises(book):
    with pytest.raises(ValueError, match="depth"):
        book.impact_price(OrderSide.BUY, D("1.8"))


@pytest.mark.parametrize("size", ["0", "-1"])
def test_impact_rejects_non_positive_size(book, size):
    with pytest.raises(ValueError):
        book.impact_price(OrderSide.BUY, D(size))


# ---- empty and crossed books, validation --------------------------------------

def test_empty_book_raises():
    b = OrderBook()
    with pytest.raises(ValueError):
        b.best_bid()
    with pytest.raises(ValueError):
        b.best_ask()
    with pytest.raises(ValueError):
        b.mid()
    with pytest.raises(ValueError):
        b.impact_price(OrderSide.BUY, D("1"))


def test_one_sided_book_has_no_spread():
    b = OrderBook()
    b.update(BookSide.BID, D("99"), D("1"))
    assert b.best_bid() == D("99")
    with pytest.raises(ValueError):
        b.spread()


def test_crossed_book_raises_on_spread_and_mid():
    b = OrderBook()
    b.update(BookSide.BID, D("101"), D("1"))
    b.update(BookSide.ASK, D("100"), D("1"))
    with pytest.raises(ValueError, match="crossed"):
        b.spread()
    with pytest.raises(ValueError, match="crossed"):
        b.mid()


def test_locked_book_has_zero_spread():
    b = OrderBook()
    b.update(BookSide.BID, D("100"), D("1"))
    b.update(BookSide.ASK, D("100"), D("1"))
    assert b.spread() == 0


def test_update_rejects_floats_and_bad_values():
    b = OrderBook()
    with pytest.raises(TypeError):
        b.update(BookSide.BID, 99.5, D("1"))
    with pytest.raises(TypeError):
        b.update(BookSide.BID, D("99.5"), 1.0)
    with pytest.raises(ValueError):
        b.update(BookSide.BID, D("0"), D("1"))
    with pytest.raises(ValueError):
        b.update(BookSide.BID, D("99.5"), D("-1"))
    with pytest.raises(TypeError):
        b.update("bid", D("99.5"), D("1"))
