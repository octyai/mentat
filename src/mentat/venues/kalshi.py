# Kalshi venue adapter implementation.

from __future__ import annotations

import logging
from typing import Any

from mentat.venues.base import VenueAdapter
from mentat.venues.kalshi_client import DEFAULT_KALSHI_BASE_URL, KalshiClient
from mentat.venues.types import FeeSchedule, NormalizedTrade, VenueConfig

logger = logging.getLogger(__name__)

# Kalshi fee structure (as of 2024)
KALSHI_TAKER_FEE = 0.07  # 7 cents per contract
KALSHI_SETTLEMENT_FEE = 0.0


def normalize_kalshi_trades(raw_trades: list[dict[str, Any]]) -> list[NormalizedTrade]:
    """Convert Kalshi API trade records to normalized format.

    Kalshi trade fields: ticker, trade_id, count (num contracts),
    yes_price (cents 1-99), created_time (ISO string), taker_side ("yes"/"no").
    """
    normalized: list[NormalizedTrade] = []
    for t in raw_trades:
        # Parse timestamp
        ts_raw = t.get("created_time", t.get("ts", ""))
        if isinstance(ts_raw, str) and ts_raw:
            # ISO timestamp -> ms
            from datetime import datetime, timezone
            try:
                dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                ts_ms = int(dt.timestamp() * 1000)
            except (ValueError, TypeError):
                ts_ms = 0
        elif isinstance(ts_raw, (int, float)):
            ts_ms = int(ts_raw)
        else:
            ts_ms = 0

        # Kalshi prices in cents (1-99), normalize to 0-1
        yes_price = t.get("yes_price", t.get("price", 50))
        price = float(yes_price) / 100.0 if float(yes_price) > 1.0 else float(yes_price)

        # Map taker_side to buy/sell
        taker_side = str(t.get("taker_side", t.get("side", "yes"))).lower()
        side = "buy" if taker_side in ("yes", "buy") else "sell"

        # Count/size
        size = float(t.get("count", t.get("size", 1)))

        normalized.append(NormalizedTrade(
            event_ts_ms=ts_ms,
            side=side,
            price=price,
            size=size,
            market_id=str(t.get("ticker", t.get("market_id", ""))),
            venue="kalshi",
            raw=t,
        ))
    return normalized


class KalshiAdapter(VenueAdapter):
    """Adapter for Kalshi prediction market."""

    def __init__(self, config: VenueConfig | None = None):
        if config is None:
            config = VenueConfig(
                venue_name="kalshi",
                base_url=DEFAULT_KALSHI_BASE_URL,
                fee_schedule=FeeSchedule(taker_fee=KALSHI_TAKER_FEE, settlement_fee=KALSHI_SETTLEMENT_FEE),
            )
        super().__init__(config)
        self._client: KalshiClient | None = None

    @property
    def venue_name(self) -> str:
        return "kalshi"

    @property
    def capabilities(self) -> set[str]:
        return {"trades", "leader_profiles", "api_live"}

    def get_fee_schedule(self) -> FeeSchedule:
        return self.config.fee_schedule

    def _get_client(self) -> KalshiClient:
        if self._client is None:
            self._client = KalshiClient(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                rate_limit_rpm=self.config.rate_limit_rpm,
                timeout=self.config.timeout_seconds,
            )
        return self._client

    def normalize_trades(self, raw_trades: list[dict[str, Any]]) -> list[NormalizedTrade]:
        return normalize_kalshi_trades(raw_trades)

    def get_market_info(self, market_id: str) -> dict[str, Any]:
        """Fetch market metadata (stub — needs live API connection)."""
        return {
            "market_id": market_id,
            "venue": "kalshi",
            "fee_rate": self.config.fee_schedule.effective_fee(),
        }
