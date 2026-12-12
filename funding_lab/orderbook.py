"""L2 order book: price levels per side, best bid/ask, spread, mid and impact price.

Each side keeps a dict (price -> size) for O(1) lookup and a sorted list of prices (ascending,
via bisect) so the best level is always at one end.

Complexity (n = price levels on the side, k = levels an order walks through)
- update, level exists, size > 0:  O(1)                 dict write
- update, new level:               O(n)                 bisect finds the slot in O(log n),
                                                        inserting shifts up to n list items
- update, size 0 (delete):         O(n)                 same shift when removing from the list
- best_bid / best_ask / spread / mid: O(1)
- impact_price:                    O(k)                 walks only the levels it consumes
- levels:                          O(n)

A heap or balanced tree (e.g. Rust's BTreeMap) makes inserts O(log n); lists are faster in
practice for the few hundred levels of a typical L2 book.

Everything is Decimal, like the rest of funding_lab.
"""
from bisect import bisect_left, insort
from decimal import Decimal
from enum import Enum
from typing import Dict, Iterator, List, Tuple


class BookSide(Enum):
    BID = "bid"
    ASK = "ask"


class OrderSide(Enum):
    BUY = "buy"    # takes liquidity from the asks
    SELL = "sell"  # takes liquidity from the bids


class OrderBook:
    def __init__(self) -> None:
        self._sizes: Dict[BookSide, Dict[Decimal, Decimal]] = {BookSide.BID: {}, BookSide.ASK: {}}
        self._prices: Dict[BookSide, List[Decimal]] = {BookSide.BID: [], BookSide.ASK: []}  # ascending

    def update(self, side: BookSide, price: Decimal, size: Decimal) -> None:
        """Set the total size at a price level. Size 0 deletes the level."""
        if not isinstance(side, BookSide):
            raise TypeError("side must be BookSide.BID or BookSide.ASK")
        for name, value in (("price", price), ("size", size)):
            if not isinstance(value, Decimal):
                raise TypeError(f"{name} must be a Decimal, not {type(value).__name__}")
        if price <= 0:
            raise ValueError(f"price must be positive, got {price}")
        if size < 0:
            raise ValueError(f"size must be non-negative, got {size}")

        sizes, prices = self._sizes[side], self._prices[side]
        if size == 0:
            if price in sizes:
                del sizes[price]
                del prices[bisect_left(prices, price)]
            return
        if price not in sizes:
            insort(prices, price)
        sizes[price] = size

    def best_bid(self) -> Decimal:
        if not self._prices[BookSide.BID]:
            raise ValueError("no bids in the book")
        return self._prices[BookSide.BID][-1]

    def best_ask(self) -> Decimal:
        if not self._prices[BookSide.ASK]:
            raise ValueError("no asks in the book")
        return self._prices[BookSide.ASK][0]

    def spread(self) -> Decimal:
        bid, ask = self.best_bid(), self.best_ask()
        if bid > ask:
            raise ValueError(f"crossed book: best bid {bid} is above best ask {ask}")
        return ask - bid

    def mid(self) -> Decimal:
        self.spread()  # raises on an empty, one-sided or crossed book
        return (self.best_bid() + self.best_ask()) / 2

    def _walk(self, side: BookSide) -> Iterator[Tuple[Decimal, Decimal]]:
        """Lazily yield (price, size), best price first."""
        prices = self._prices[side]
        for price in (reversed(prices) if side is BookSide.BID else prices):
            yield price, self._sizes[side][price]

    def levels(self, side: BookSide) -> List[Tuple[Decimal, Decimal]]:
        """All (price, size) pairs, best price first."""
        return list(self._walk(side))

    def impact_price(self, side: OrderSide, size: Decimal) -> Decimal:
        """Average price (VWAP) paid or received for a market order of `size`.

        A buy walks the asks upwards, a sell walks the bids downwards. Raises if the book
        does not hold enough size on that side.
        """
        if not isinstance(side, OrderSide):
            raise TypeError("side must be OrderSide.BUY or OrderSide.SELL")
        if size <= 0:
            raise ValueError(f"size must be positive, got {size}")
        book_side = BookSide.ASK if side is OrderSide.BUY else BookSide.BID

        remaining, cost = size, Decimal(0)
        for price, level_size in self._walk(book_side):
            take = min(remaining, level_size)
            cost += take * price
            remaining -= take
            if remaining == 0:
                return cost / size
        raise ValueError(f"not enough depth: {size - remaining} available on the {book_side.value}s, {size} asked")
