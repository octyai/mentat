# Kalshi REST API client with pagination and rate limiting.

from __future__ import annotations

import logging
import os
import time
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_KALSHI_BASE_URL = "https://trading-api.kalshi.com/trade-api/v2"


class KalshiClient:
    """REST client for Kalshi prediction market API.

    Auth via MENTAT_KALSHI_API_KEY env var or explicit api_key parameter.
    Base URL from MENTAT_KALSHI_BASE_URL env var or default.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        rate_limit_rpm: int = 60,
        timeout: float = 30.0,
    ):
        self.api_key = api_key or os.environ.get("MENTAT_KALSHI_API_KEY", "")
        self.base_url = (
            base_url
            or os.environ.get("MENTAT_KALSHI_BASE_URL")
            or DEFAULT_KALSHI_BASE_URL
        ).rstrip("/")
        self.rate_limit_rpm = rate_limit_rpm
        self.timeout = timeout
        self._last_request_time: float = 0.0
        self._min_interval = 60.0 / max(rate_limit_rpm, 1)

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _rate_limit(self) -> None:
        """Enforce rate limiting between requests."""
        now = time.monotonic()
        elapsed = now - self._last_request_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request_time = time.monotonic()

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Make an HTTP request using httpx."""
        self._rate_limit()
        url = f"{self.base_url}{path}"
        logger.debug("kalshi request: %s %s params=%s", method, url, params)
        try:
            import httpx
        except ImportError:
            raise NotImplementedError(
                "httpx is required for live Kalshi API access. Install with: pip install httpx"
            )
        headers = self._headers()
        with httpx.Client(timeout=self.timeout) as client:
            if method.upper() == "GET":
                resp = client.get(url, params=params, headers=headers)
            elif method.upper() == "POST":
                resp = client.post(url, json=params, headers=headers)
            else:
                resp = client.request(method.upper(), url, params=params, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def get_trades(
        self,
        ticker: str,
        *,
        limit: int = 100,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """Fetch trades for a market ticker.

        Returns dict with 'trades' list and optional 'cursor' for pagination.
        """
        params: dict[str, Any] = {"ticker": ticker, "limit": limit}
        if cursor:
            params["cursor"] = cursor
        return self._request("GET", "/markets/trades", params=params)

    def get_all_trades(self, ticker: str, max_pages: int = 10) -> list[dict[str, Any]]:
        """Fetch all trades with automatic pagination."""
        all_trades: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(max_pages):
            result = self.get_trades(ticker, cursor=cursor)
            trades = result.get("trades", [])
            all_trades.extend(trades)
            cursor = result.get("cursor")
            if not cursor or not trades:
                break
        return all_trades

    def get_market(self, ticker: str) -> dict[str, Any]:
        """Fetch market metadata by ticker."""
        return self._request("GET", f"/markets/{ticker}")
