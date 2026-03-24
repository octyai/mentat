"""Polymarket research API client for market and trade enumeration.

Ported from PMA src/indexers/polymarket/client.py (MIT license).
Delegates HTTP transport to mentat.polymarket.data_api.PolymarketDataApi.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from typing import Any

from mentat.polymarket.data_api import PolymarketDataApi
from mentat.research.indexers.polymarket.models import Market, Trade

logger = logging.getLogger(__name__)


class PolymarketResearchClient:
    """Polymarket client for research data collection.

    Wraps PolymarketDataApi for HTTP transport, converts raw responses
    to research-specific Market/Trade models.
    """

    def __init__(
        self,
        gamma_url: str | None = None,
        data_url: str | None = None,
        api_key: str | None = None,
        rate_limit_rpm: int = 60,
    ):
        from mentat.polymarket.data_api import (
            DEFAULT_DATA_API_URL,
            DEFAULT_GAMMA_API_URL,
        )

        resolved_gamma = gamma_url or os.getenv("MENTAT_POLYMARKET_GAMMA_URL", DEFAULT_GAMMA_API_URL)
        resolved_data = data_url or os.getenv("MENTAT_POLYMARKET_DATA_URL", DEFAULT_DATA_API_URL)

        # api_key is unused by the public endpoints but kept for interface compat
        self._api_key = api_key or os.getenv("MENTAT_POLYMARKET_API_KEY")

        rps = max(rate_limit_rpm / 60.0, 0.1)
        self._api = PolymarketDataApi(
            data_api_url=resolved_data,
            gamma_api_url=resolved_gamma,
            rate_limit_rps=rps,
        )

    def __enter__(self) -> PolymarketResearchClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        self._api.close()

    def get_markets(self, limit: int = 500, offset: int = 0, **kwargs: Any) -> list[Market]:
        raw_markets = self._api.fetch_gamma_markets(limit=limit, offset=offset, **kwargs)
        return [Market.from_dict(m) for m in raw_markets]

    def iter_markets(
        self, limit: int = 500, offset: int = 0,
    ) -> Generator[tuple[list[Market], int], None, None]:
        current_offset = offset
        while True:
            markets = self.get_markets(limit=limit, offset=current_offset)
            if not markets:
                yield [], -1
                break

            next_offset = current_offset + len(markets)
            yield markets, next_offset

            if len(markets) < limit:
                break
            current_offset = next_offset

    def get_trades(self, limit: int = 500, offset: int = 0) -> list[Trade]:
        raw = self._api._get(self._api._data_url, "/trades", params={
            "limit": min(limit, 500),
            "offset": offset,
        })
        if isinstance(raw, list):
            return [Trade.from_dict(t) for t in raw]
        return [Trade.from_dict(t) for t in raw.get("trades", raw)] if isinstance(raw, dict) else []

    def iter_trades(
        self, limit: int = 500, offset: int = 0,
    ) -> Generator[tuple[list[Trade], int], None, None]:
        current_offset = offset
        while True:
            trades = self.get_trades(limit=limit, offset=current_offset)
            if not trades:
                yield [], -1
                break

            next_offset = current_offset + len(trades)
            yield trades, next_offset

            if len(trades) < limit:
                break
            current_offset = next_offset
