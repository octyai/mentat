"""Kalshi research API client with full market enumeration and pagination.

Ported from PMA src/indexers/kalshi/client.py (MIT license).
Enhanced with mentat auth pattern (MENTAT_KALSHI_API_KEY env var) and rate limiting.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Generator
from typing import Any

import httpx

from mentat.research.common.client import retry_request
from mentat.research.indexers.kalshi.models import Market, Trade

logger = logging.getLogger(__name__)

KALSHI_API_HOST = "https://api.elections.kalshi.com/trade-api/v2"


class KalshiResearchClient:
    """Full-featured Kalshi client for research data collection."""

    def __init__(
        self,
        host: str | None = None,
        api_key: str | None = None,
        rate_limit_rpm: int = 60,
    ):
        self.host = host or os.getenv("MENTAT_KALSHI_BASE_URL", KALSHI_API_HOST)
        self._api_key = api_key or os.getenv("MENTAT_KALSHI_API_KEY")
        self._rate_limit_rpm = rate_limit_rpm
        self._last_request_time = 0.0

        headers: dict[str, str] = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        self.client = httpx.Client(base_url=self.host, timeout=30.0, headers=headers)

    def __enter__(self) -> KalshiResearchClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.client.close()

    def close(self) -> None:
        self.client.close()

    def _rate_limit(self) -> None:
        if self._rate_limit_rpm <= 0:
            return
        min_interval = 60.0 / self._rate_limit_rpm
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self._last_request_time = time.monotonic()

    @retry_request()
    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._rate_limit()
        response = self.client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    def get_market(self, ticker: str) -> Market:
        data = self._get(f"/markets/{ticker}")
        return Market.from_dict(data["market"])

    def get_market_trades(
        self,
        ticker: str,
        limit: int = 1000,
        min_ts: int | None = None,
        max_ts: int | None = None,
    ) -> list[Trade]:
        all_trades: list[Trade] = []
        cursor = None

        while True:
            params: dict[str, Any] = {"ticker": ticker, "limit": limit}
            if cursor:
                params["cursor"] = cursor
            if min_ts is not None:
                params["min_ts"] = min_ts
            if max_ts is not None:
                params["max_ts"] = max_ts

            data = self._get("/markets/trades", params=params)
            trades = [Trade.from_dict(t) for t in data.get("trades", [])]
            if trades:
                all_trades.extend(trades)

            cursor = data.get("cursor")
            if not cursor:
                break

        return all_trades

    def list_all_markets(self, limit: int = 200) -> list[Market]:
        all_markets: list[Market] = []
        cursor = None

        while True:
            params: dict[str, Any] = {"limit": limit}
            if cursor:
                params["cursor"] = cursor

            data = self._get("/markets", params=params)
            markets = [Market.from_dict(m) for m in data.get("markets", [])]
            if markets:
                all_markets.extend(markets)
                logger.info("Fetched %d markets (total: %d)", len(markets), len(all_markets))

            cursor = data.get("cursor")
            if not cursor:
                break

        return all_markets

    def iter_markets(
        self,
        limit: int = 200,
        cursor: str | None = None,
        min_close_ts: int | None = None,
        max_close_ts: int | None = None,
    ) -> Generator[tuple[list[Market], str | None], None, None]:
        while True:
            params: dict[str, Any] = {"limit": limit}
            if cursor:
                params["cursor"] = cursor
            if min_close_ts is not None:
                params["min_close_ts"] = min_close_ts
            if max_close_ts is not None:
                params["max_close_ts"] = max_close_ts

            data = self._get("/markets", params=params)
            markets = [Market.from_dict(m) for m in data.get("markets", [])]
            cursor = data.get("cursor")

            yield markets, cursor

            if not cursor:
                break
