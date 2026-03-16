# Metaculus REST API client with rate limiting.

from __future__ import annotations

import logging
import os
import time
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_METACULUS_BASE_URL = "https://www.metaculus.com/api2"


class MetaculusClient:
    """REST client for Metaculus API.

    Auth via MENTAT_METACULUS_API_KEY env var or explicit api_key parameter.
    Base URL from MENTAT_METACULUS_BASE_URL env var or default.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        rate_limit_rpm: int = 30,
        timeout: float = 30.0,
    ):
        self.api_key = api_key or os.environ.get("MENTAT_METACULUS_API_KEY", "")
        self.base_url = (
            base_url
            or os.environ.get("MENTAT_METACULUS_BASE_URL")
            or DEFAULT_METACULUS_BASE_URL
        ).rstrip("/")
        self.rate_limit_rpm = rate_limit_rpm
        self.timeout = timeout
        self._last_request_time: float = 0.0
        self._min_interval = 60.0 / max(rate_limit_rpm, 1)

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Token {self.api_key}"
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
        logger.debug("metaculus request: %s %s params=%s", method, url, params)
        try:
            import httpx
        except ImportError:
            raise NotImplementedError(
                "httpx is required for live Metaculus API access. Install with: pip install httpx"
            )
        headers = self._headers()
        with httpx.Client(timeout=self.timeout) as client:
            if method.upper() == "GET":
                resp = client.get(url, params=params, headers=headers)
            else:
                resp = client.request(method.upper(), url, params=params, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def get_question(self, question_id: int | str) -> dict[str, Any]:
        """Fetch question metadata by ID."""
        return self._request("GET", f"/questions/{question_id}/")

    def get_predictions(
        self,
        question_id: int | str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Fetch predictions for a question.

        Returns dict with 'results' list and pagination info.
        """
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        return self._request("GET", f"/questions/{question_id}/predictions/", params=params)
