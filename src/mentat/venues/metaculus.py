# Metaculus venue adapter implementation.

from __future__ import annotations

import logging
from typing import Any

from mentat.venues.base import VenueAdapter
from mentat.venues.metaculus_client import DEFAULT_METACULUS_BASE_URL, MetaculusClient
from mentat.venues.types import FeeSchedule, NormalizedTrade, VenueConfig

logger = logging.getLogger(__name__)


class MetaculusAdapter(VenueAdapter):
    """Adapter for Metaculus forecasting platform.

    Metaculus is not a trading venue — it's a forecasting/prediction platform.
    We model prediction updates as directional signals relative to the
    community median, normalizing them into the NormalizedTrade schema.
    """

    def __init__(self, config: VenueConfig | None = None):
        if config is None:
            config = VenueConfig(
                venue_name="metaculus",
                base_url=DEFAULT_METACULUS_BASE_URL,
                fee_schedule=FeeSchedule(
                    maker_fee=0.0, taker_fee=0.0,
                    settlement_fee=0.0, withdrawal_fee=0.0,
                ),
                rate_limit_rpm=30,
            )
        super().__init__(config)
        self._client: MetaculusClient | None = None

    @property
    def venue_name(self) -> str:
        return "metaculus"

    @property
    def capabilities(self) -> set[str]:
        return {"predictions", "api_live"}

    def get_fee_schedule(self) -> FeeSchedule:
        return self.config.fee_schedule

    def _get_client(self) -> MetaculusClient:
        if self._client is None:
            self._client = MetaculusClient(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                rate_limit_rpm=self.config.rate_limit_rpm,
                timeout=self.config.timeout_seconds,
            )
        return self._client

    def normalize_trades(self, raw_trades: list[dict[str, Any]]) -> list[NormalizedTrade]:
        """Convert Metaculus prediction records to normalized format.

        Metaculus prediction fields: t (timestamp), x (prediction value 0-1),
        question_id, community_prediction (median).

        Direction is relative to community median:
        - prediction > community_median → "buy" (forecaster is more bullish)
        - prediction <= community_median → "sell" (forecaster is more bearish)
        """
        normalized: list[NormalizedTrade] = []
        for t in raw_trades:
            # Timestamp: Metaculus uses Unix seconds or ms
            ts_raw = t.get("t", t.get("event_ts_ms", t.get("timestamp", 0)))
            ts_ms = int(ts_raw) if int(ts_raw) > 1e12 else int(ts_raw) * 1000

            prediction = float(t.get("x", t.get("prediction", t.get("price", 0.5))))
            community = float(t.get("community_prediction", t.get("median", 0.5)))

            side = "buy" if prediction > community else "sell"
            size = float(t.get("weight", t.get("size", 1.0)))
            market_id = str(t.get("question_id", t.get("market_id", "")))

            normalized.append(NormalizedTrade(
                event_ts_ms=ts_ms,
                side=side,
                price=prediction,
                size=abs(size),
                market_id=market_id,
                venue="metaculus",
                raw=t,
            ))
        return normalized

    def get_market_info(self, market_id: str) -> dict[str, Any]:
        """Return question metadata stub (real implementation would call Metaculus API)."""
        return {
            "market_id": market_id,
            "venue": "metaculus",
            "fee_rate": 0.0,
        }
