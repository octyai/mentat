# Abstract venue adapter interface.

from __future__ import annotations

import abc
import logging
from typing import Any

import pandas as pd

from mentat.venues.types import FeeSchedule, NormalizedTrade, VenueConfig

logger = logging.getLogger(__name__)


class VenueAdapter(abc.ABC):
    """Abstract base class for prediction market venue adapters."""

    def __init__(self, config: VenueConfig):
        self.config = config

    @property
    @abc.abstractmethod
    def venue_name(self) -> str:
        """Unique venue identifier (e.g., 'polymarket', 'kalshi')."""
        ...

    @abc.abstractmethod
    def get_fee_schedule(self) -> FeeSchedule:
        """Return the venue's fee schedule."""
        ...

    @abc.abstractmethod
    def normalize_trades(self, raw_trades: list[dict[str, Any]]) -> list[NormalizedTrade]:
        """Convert venue-specific trade records to normalized format."""
        ...

    @property
    def capabilities(self) -> set[str]:
        """Venue capabilities. Override in subclasses."""
        return {"trades"}

    @abc.abstractmethod
    def get_market_info(self, market_id: str) -> dict[str, Any]:
        """Fetch metadata for a specific market."""
        ...

    def trades_to_dataframe(self, trades: list[NormalizedTrade]) -> pd.DataFrame:
        """Convert normalized trades to a DataFrame matching mentat schema."""
        if not trades:
            return pd.DataFrame(columns=["event_ts_ms", "side", "price", "size", "market_id", "venue"])
        records = [t.to_dict() for t in trades]
        df = pd.DataFrame(records)
        df = df.sort_values("event_ts_ms").reset_index(drop=True)
        return df

    def to_dict(self) -> dict[str, Any]:
        """Return adapter metadata."""
        return {
            "venue_name": self.venue_name,
            "capabilities": sorted(self.capabilities),
            "fee_schedule": self.get_fee_schedule().to_dict(),
            "config": {
                "base_url": self.config.base_url,
                "rate_limit_rpm": self.config.rate_limit_rpm,
                "timeout_seconds": self.config.timeout_seconds,
            },
        }
