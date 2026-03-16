# Manifold Markets REST API client with rate limiting.

from __future__ import annotations

import logging
import os
import time
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_MANIFOLD_BASE_URL = "https://api.manifold.markets/v0"


class ManifoldClient:
    """REST client for Manifold Markets API.

    Auth via MENTAT_MANIFOLD_API_KEY env var or explicit api_key parameter.
    Base URL from MENTAT_MANIFOLD_BASE_URL env var or default.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        rate_limit_rpm: int = 60,
        timeout: float = 30.0,
    ):
        self.api_key = api_key or os.environ.get("MENTAT_MANIFOLD_API_KEY", "")
        self.base_url = (
            base_url
            or os.environ.get("MENTAT_MANIFOLD_BASE_URL")
            or DEFAULT_MANIFOLD_BASE_URL
        ).rstrip("/")
        self.rate_limit_rpm = rate_limit_rpm
        self.timeout = timeout
        self._last_request_time: float = 0.0
        self._min_interval = 60.0 / max(rate_limit_rpm, 1)

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Key {self.api_key}"
        return headers

    def _rate_limit(self) -> None:
        """Enforce rate limiting between requests."""
        now = time.monotonic()
        elapsed = now - self._last_request_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request_time = time.monotonic()

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None) -> Any:
        """Make an HTTP request using httpx."""
        self._rate_limit()
        url = f"{self.base_url}{path}"
        logger.debug("manifold request: %s %s params=%s", method, url, params)
        try:
            import httpx
        except ImportError:
            raise NotImplementedError(
                "httpx is required for live Manifold API access. Install with: pip install httpx"
            )
        headers = self._headers()
        with httpx.Client(timeout=self.timeout) as client:
            if method.upper() == "GET":
                resp = client.get(url, params=params, headers=headers)
            else:
                resp = client.request(method.upper(), url, params=params, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def get_bets(
        self,
        user_id: str,
        *,
        limit: int = 1000,
        before: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch bets for a user.

        Returns list of bet objects.
        """
        params: dict[str, Any] = {"userId": user_id, "limit": limit}
        if before:
            params["before"] = before
        return self._request("GET", "/bets", params=params)

    def get_market(self, market_id: str) -> dict[str, Any]:
        """Fetch market metadata by ID or slug."""
        return self._request("GET", f"/market/{market_id}")

    def get_markets(
        self,
        *,
        limit: int = 100,
        sort: str = "newest",
        term: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search/list markets."""
        params: dict[str, Any] = {"limit": limit, "sort": sort}
        if term:
            params["term"] = term
        return self._request("GET", "/markets", params=params)
