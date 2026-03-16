# Manifold Markets venue adapter implementation.

from __future__ import annotations

import logging
from typing import Any

from mentat.venues.base import VenueAdapter
from mentat.venues.manifold_client import DEFAULT_MANIFOLD_BASE_URL, ManifoldClient
from mentat.venues.types import FeeSchedule, NormalizedTrade, VenueConfig

logger = logging.getLogger(__name__)

# Manifold is play-money by default; mana has no real fee
MANIFOLD_TAKER_FEE = 0.0


class ManifoldAdapter(VenueAdapter):
    """Adapter for Manifold Markets prediction market."""

    def __init__(self, config: VenueConfig | None = None):
        if config is None:
            config = VenueConfig(
                venue_name="manifold",
                base_url=DEFAULT_MANIFOLD_BASE_URL,
                fee_schedule=FeeSchedule(taker_fee=MANIFOLD_TAKER_FEE),
            )
        super().__init__(config)
        self._client: ManifoldClient | None = None

    @property
    def venue_name(self) -> str:
        return "manifold"

    @property
    def capabilities(self) -> set[str]:
        return {"trades", "leader_profiles", "api_live"}

    def get_fee_schedule(self) -> FeeSchedule:
        return self.config.fee_schedule

    def _get_client(self) -> ManifoldClient:
        if self._client is None:
            self._client = ManifoldClient(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                rate_limit_rpm=self.config.rate_limit_rpm,
                timeout=self.config.timeout_seconds,
            )
        return self._client

    def normalize_trades(self, raw_trades: list[dict[str, Any]]) -> list[NormalizedTrade]:
        """Convert Manifold bet records to normalized format.

        Manifold bet fields: createdTime (ms), outcome ("YES"/"NO"),
        probAfter (0-1), amount (mana), contractId.
        """
        normalized: list[NormalizedTrade] = []
        for t in raw_trades:
            ts_ms = int(t.get("createdTime", t.get("event_ts_ms", 0)))

            outcome = str(t.get("outcome", t.get("side", "YES"))).upper()
            side = "buy" if outcome in ("YES", "BUY") else "sell"

            price = float(t.get("probAfter", t.get("price", 0.5)))
            size = float(t.get("amount", t.get("size", 0)))
            market_id = str(t.get("contractId", t.get("market_id", "")))

            normalized.append(NormalizedTrade(
                event_ts_ms=ts_ms,
                side=side,
                price=price,
                size=abs(size),
                market_id=market_id,
                venue="manifold",
                raw=t,
            ))
        return normalized

    def get_market_info(self, market_id: str) -> dict[str, Any]:
        """Return market metadata stub (real implementation would call Manifold API)."""
        return {
            "market_id": market_id,
            "venue": "manifold",
            "fee_rate": self.config.fee_schedule.taker_fee,
        }
