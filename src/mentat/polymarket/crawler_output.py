# Crawler output: publish scored candidates to Dragonfly for Crank consumption.

from __future__ import annotations

import json
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


class CrawlerPublisher:
    """Publishes crawler results to Dragonfly (Redis-compatible) keys.

    Keys written:
    - candidates_key: JSON array of scored candidates (with TTL)
    - pipeline_key: JSON object with scan metadata (with TTL)
    - update_channel: PUBLISH notification for Crank to re-read

    Falls back gracefully if Dragonfly is unavailable.
    """

    def __init__(
        self,
        *,
        candidates_key: str = "crank:crawler:candidates",
        pipeline_key: str = "crank:crawler:pipeline_status",
        update_channel: str = "crank:crawler:updated",
        ttl_secs: int = 7200,
        dragonfly_url: str | None = None,
    ):
        self._candidates_key = candidates_key
        self._pipeline_key = pipeline_key
        self._update_channel = update_channel
        self._ttl_secs = ttl_secs
        self._client: Any = None
        url = dragonfly_url or os.environ.get("DRAGONFLY_URL")
        if url:
            self._connect(url)

    def _connect(self, url: str) -> None:
        try:
            import redis as redis_lib

            self._client = redis_lib.Redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
            )
            self._client.ping()
            logger.info("[crawler-output] connected to Dragonfly at %s", url)
        except Exception as exc:
            logger.warning("[crawler-output] Dragonfly connection failed: %s", exc)
            self._client = None

    @property
    def connected(self) -> bool:
        return self._client is not None

    def publish_candidates(self, candidates: list[dict[str, Any]]) -> bool:
        """Write scored candidates to Dragonfly."""
        if self._client is None:
            logger.warning("[crawler-output] no Dragonfly connection; candidates not published")
            return False
        try:
            payload = json.dumps(candidates, default=str)
            self._client.set(self._candidates_key, payload, ex=self._ttl_secs)
            logger.info(
                "[crawler-output] published %d candidates to %s (ttl=%ds)",
                len(candidates), self._candidates_key, self._ttl_secs,
            )
            return True
        except Exception as exc:
            logger.warning("[crawler-output] publish_candidates failed: %s", exc)
            return False

    def publish_pipeline_status(self, status: dict[str, Any]) -> bool:
        """Write pipeline status to Dragonfly."""
        if self._client is None:
            logger.warning("[crawler-output] no Dragonfly connection; status not published")
            return False
        try:
            payload = json.dumps(status, default=str)
            self._client.set(self._pipeline_key, payload, ex=self._ttl_secs)
            logger.debug("[crawler-output] published pipeline status to %s", self._pipeline_key)
            return True
        except Exception as exc:
            logger.warning("[crawler-output] publish_pipeline_status failed: %s", exc)
            return False

    def notify_updated(self) -> None:
        """Send update notification via pub/sub."""
        if self._client is None:
            return
        try:
            self._client.publish(self._update_channel, "")
        except Exception as exc:
            logger.debug("[crawler-output] notify failed: %s", exc)

    def publish_all(
        self,
        candidates: list[dict[str, Any]],
        pipeline_status: dict[str, Any],
    ) -> None:
        """Publish candidates + status + notification in one call."""
        self.publish_candidates(candidates)
        self.publish_pipeline_status(pipeline_status)
        self.notify_updated()

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None
