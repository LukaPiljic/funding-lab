"""Rolling statistics in O(1) per update: Welford mean/variance and a rolling z-score.

Complexity
- Welford.update / remove: O(1) time, O(1) memory (count, mean, M2).
- RollingZScore.update: O(1) amortised time, O(window) memory (a deque of the window's values).

Floats, not Decimal: this is statistics, not accounting.

Example: how unusual is the latest funding print compared with the last week of prints?
    z = RollingZScore(window=21)          # 21 Binance 8h prints = 7 days
    for rate in funding["rate"]:
        score = z.update(rate)            # None until 21 values have been seen
"""
import math
from collections import deque
from typing import Deque, Optional


class Welford:
    """Running mean and sample variance (ddof=1) without storing the data.

    Welford's update is numerically stable: unlike sum(x^2) - n*mean^2 it does not cancel
    catastrophically when the mean is large compared with the spread.
    """

    def __init__(self) -> None:
        self.count = 0
        self._mean = 0.0
        self._m2 = 0.0  # sum of squared deviations from the running mean

    def update(self, x: float) -> None:
        self.count += 1
        delta = x - self._mean
        self._mean += delta / self.count
        self._m2 += delta * (x - self._mean)

    def remove(self, x: float) -> None:
        """Undo update(x) for a value that is currently in the set (used by sliding windows)."""
        if self.count == 0:
            raise ValueError("cannot remove from an empty Welford")
        if self.count == 1:
            self.__init__()
            return
        self.count -= 1
        delta = x - self._mean
        self._mean -= delta / self.count
        self._m2 = max(0.0, self._m2 - delta * (x - self._mean))  # clamp tiny negative rounding

    @property
    def mean(self) -> float:
        return self._mean if self.count else math.nan

    @property
    def variance(self) -> float:
        return self._m2 / (self.count - 1) if self.count > 1 else math.nan

    @property
    def std(self) -> float:
        return math.sqrt(self.variance) if self.count > 1 else math.nan


class RollingZScore:
    """z-score of the newest value against the last `window` values (including itself).

    update() returns None until the window is full. A window whose values are all equal has
    no spread, so its z-score is 0.0 rather than a division by zero.
    """

    def __init__(self, window: int) -> None:
        if window < 2:
            raise ValueError(f"window must be at least 2, got {window}")
        self.window = window
        self._values: Deque[float] = deque()
        self._stats = Welford()
        self._run = 0  # how many of the latest values (in a row) equal the newest one

    def update(self, x: float) -> Optional[float]:
        self._run = self._run + 1 if self._values and x == self._values[-1] else 1
        self._values.append(x)
        self._stats.update(x)
        if len(self._values) > self.window:
            self._stats.remove(self._values.popleft())
        if len(self._values) < self.window:
            return None
        if self._run >= self.window:
            # Constant window: spread is exactly 0. Rebuild the stats once so rounding left
            # over from earlier, varied values cannot leak into later windows.
            if self._run == self.window:
                self._rebuild()
            return 0.0
        return (x - self._stats.mean) / self._stats.std

    def _rebuild(self) -> None:
        self._stats = Welford()
        for value in self._values:
            self._stats.update(value)
