"""Streaming indicator adapters with incremental state and checkpoint/restore."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


class StreamingRSI:
    """Incremental RSI computation with state persistence."""

    def __init__(self, period: int = 14) -> None:
        self.period = period
        self._gains: deque[float] = deque(maxlen=period)
        self._losses: deque[float] = deque(maxlen=period)
        self._prev_close: float | None = None
        self._avg_gain: float = 0.0
        self._avg_loss: float = 0.0
        self._count: int = 0

    def update(self, close: float) -> float | None:
        """Update with new close price, return RSI or None if insufficient data."""
        if self._prev_close is not None:
            change = close - self._prev_close
            gain = max(change, 0.0)
            loss = max(-change, 0.0)
            self._gains.append(gain)
            self._losses.append(loss)
            self._count += 1
        self._prev_close = close

        if self._count < self.period:
            return None

        if self._count == self.period:
            self._avg_gain = sum(self._gains) / self.period
            self._avg_loss = sum(self._losses) / self.period
        else:
            self._avg_gain = (self._avg_gain * (self.period - 1) + self._gains[-1]) / self.period
            self._avg_loss = (self._avg_loss * (self.period - 1) + self._losses[-1]) / self.period

        if self._avg_loss < 1e-10:
            return 100.0
        rs = self._avg_gain / self._avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    def checkpoint(self) -> dict[str, Any]:
        """Save state for persistence."""
        return {
            "period": self.period,
            "gains": list(self._gains),
            "losses": list(self._losses),
            "prev_close": self._prev_close,
            "avg_gain": self._avg_gain,
            "avg_loss": self._avg_loss,
            "count": self._count,
        }

    def restore(self, state: dict[str, Any]) -> None:
        """Restore state from checkpoint."""
        self.period = state["period"]
        self._gains = deque(state["gains"], maxlen=self.period)
        self._losses = deque(state["losses"], maxlen=self.period)
        self._prev_close = state["prev_close"]
        self._avg_gain = state["avg_gain"]
        self._avg_loss = state["avg_loss"]
        self._count = state["count"]


class StreamingATR:
    """Incremental Average True Range computation."""

    def __init__(self, period: int = 14) -> None:
        self.period = period
        self._tr_values: deque[float] = deque(maxlen=period)
        self._prev_close: float | None = None
        self._atr: float = 0.0
        self._count: int = 0

    def update(self, high: float, low: float, close: float) -> float | None:
        """Update with new OHLC bar, return ATR or None."""
        if self._prev_close is not None:
            tr = max(
                high - low,
                abs(high - self._prev_close),
                abs(low - self._prev_close),
            )
        else:
            tr = high - low

        self._tr_values.append(tr)
        self._prev_close = close
        self._count += 1

        if self._count < self.period:
            return None

        if self._count == self.period:
            self._atr = sum(self._tr_values) / self.period
        else:
            self._atr = (self._atr * (self.period - 1) + tr) / self.period

        return self._atr

    def checkpoint(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "tr_values": list(self._tr_values),
            "prev_close": self._prev_close,
            "atr": self._atr,
            "count": self._count,
        }

    def restore(self, state: dict[str, Any]) -> None:
        self.period = state["period"]
        self._tr_values = deque(state["tr_values"], maxlen=self.period)
        self._prev_close = state["prev_close"]
        self._atr = state["atr"]
        self._count = state["count"]


class StreamingBBWidth:
    """Incremental Bollinger Band Width computation."""

    def __init__(self, period: int = 20, num_std: float = 2.0) -> None:
        self.period = period
        self.num_std = num_std
        self._values: deque[float] = deque(maxlen=period)

    def update(self, close: float) -> float | None:
        """Update with new close, return BB width or None."""
        self._values.append(close)
        if len(self._values) < self.period:
            return None

        arr = np.array(self._values)
        mean = np.mean(arr)
        std = np.std(arr)

        if mean < 1e-10:
            return 0.0

        upper = mean + self.num_std * std
        lower = mean - self.num_std * std
        return (upper - lower) / mean

    def checkpoint(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "num_std": self.num_std,
            "values": list(self._values),
        }

    def restore(self, state: dict[str, Any]) -> None:
        self.period = state["period"]
        self.num_std = state["num_std"]
        self._values = deque(state["values"], maxlen=self.period)
