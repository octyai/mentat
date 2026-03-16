# Polymarket venue adapter implementation.

from __future__ import annotations

import logging
from typing import Any

from mentat.venues.base import VenueAdapter
from mentat.venues.types import FeeSchedule, NormalizedTrade, VenueConfig

logger = logging.getLogger(__name__)

# Default Polymarket config
POLYMARKET_BASE_URL = "https://clob.polymarket.com"
POLYMARKET_FEE_RATE = 0.02


class PolymarketAdapter(VenueAdapter):
    """Adapter for Polymarket prediction market."""

    def __init__(self, config: VenueConfig | None = None):
        if config is None:
            config = VenueConfig(
                venue_name="polymarket",
                base_url=POLYMARKET_BASE_URL,
                fee_schedule=FeeSchedule(taker_fee=POLYMARKET_FEE_RATE),
            )
        super().__init__(config)

    @property
    def venue_name(self) -> str:
        return "polymarket"

    @property
    def capabilities(self) -> set[str]:
        return {"trades", "leader_profiles", "order_book", "api_live"}

    def get_fee_schedule(self) -> FeeSchedule:
        return self.config.fee_schedule

    def normalize_trades(self, raw_trades: list[dict[str, Any]]) -> list[NormalizedTrade]:
        """Convert Polymarket CLOB trade records to normalized format."""
        normalized: list[NormalizedTrade] = []
        for t in raw_trades:
            normalized.append(NormalizedTrade(
                event_ts_ms=int(t.get("timestamp", t.get("event_ts_ms", 0))),
                side=str(t.get("side", "buy")).lower(),
                price=float(t.get("price", 0)),
                size=float(t.get("size", t.get("amount", 0))),
                market_id=str(t.get("market", t.get("market_id", ""))),
                venue="polymarket",
                raw=t,
            ))
        return normalized

    def get_market_info(self, market_id: str) -> dict[str, Any]:
        """Return market metadata stub (real implementation would call CLOB API)."""
        return {
            "market_id": market_id,
            "venue": "polymarket",
            "fee_rate": self.config.fee_schedule.taker_fee,
        }
