"""Polymarket research API client for market and trade enumeration.

Ported from PMA src/indexers/polymarket/client.py (MIT license).
Enhanced with mentat auth pattern and rate limiting.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Generator
from typing import Any

import httpx

from mentat.research.common.client import retry_request
from mentat.research.indexers.polymarket.models import Market, Trade

logger = logging.getLogger(__name__)

GAMMA_API_URL = "https://gamma-api.polymarket.com"
DATA_API_URL = "https://data-api.polymarket.com"


class PolymarketResearchClient:
    """Full-featured Polymarket client for research data collection."""

    def __init__(
        self,
        gamma_url: str | None = None,
        data_url: str | None = None,
        api_key: str | None = None,
        rate_limit_rpm: int = 60,
    ):
        self.gamma_url = gamma_url or os.getenv("MENTAT_POLYMARKET_GAMMA_URL", GAMMA_API_URL)
        self.data_url = data_url or os.getenv("MENTAT_POLYMARKET_DATA_URL", DATA_API_URL)
        self._api_key = api_key or os.getenv("MENTAT_POLYMARKET_API_KEY")
        self._rate_limit_rpm = rate_limit_rpm
        self._last_request_time = 0.0

        headers: dict[str, str] = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        self.client = httpx.Client(timeout=30.0, headers=headers)

    def __enter__(self) -> PolymarketResearchClient:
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
    def _get(self, url: str, params: dict[str, Any] | None = None) -> dict | list:
        self._rate_limit()
        response = self.client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def get_markets(self, limit: int = 500, offset: int = 0, **kwargs: Any) -> list[Market]:
        params = {"limit": limit, "offset": offset, **kwargs}
        data = self._get(f"{self.gamma_url}/markets", params=params)
        if isinstance(data, list):
            return [Market.from_dict(m) for m in data]
        return [Market.from_dict(m) for m in data.get("markets", data)]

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
        params = {"limit": min(limit, 500), "offset": offset}
        data = self._get(f"{self.data_url}/trades", params=params)
        if isinstance(data, list):
            return [Trade.from_dict(t) for t in data]
        return [Trade.from_dict(t) for t in data.get("trades", data)]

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
