"""Dragonfly (Redis-compatible) bridge for mentat EventBus events.

Publishes all EventBus events to the `crank:mentat_events` channel.
Fire-and-forget: failures are logged but never block the caller.

Usage:
    from mentat.api.dragonfly import init_dragonfly_bridge, get_dragonfly_bridge

    bridge = init_dragonfly_bridge("redis://127.0.0.1:6379")
    bridge.publish_event(event)  # non-blocking
"""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from mentat.api.event_bus import Event

logger = logging.getLogger(__name__)

CH_MENTAT_EVENTS = "crank:mentat_events"

# Crank → Mentat subscription channels
CH_ORDERS = "crank:orders"
CH_REGIME = "crank:regime"
CH_RISK = "crank:risk"
CH_STRATEGY_EVENTS = "crank:strategy_events"
CH_WALLET_INTEL = "crank:wallet_intel"
CH_MARKET_DISCOVERY = "crank:market_discovery"
CH_COPYTRADE = "crank:copytrade"
CH_CRAWLER_TRIGGER = "crank:crawler:trigger_scan"
CH_DISCOVERY_CANDIDATE = "crank:discovery:new_candidate"

ALL_CRANK_CHANNELS = [
    CH_ORDERS,
    CH_REGIME,
    CH_RISK,
    CH_STRATEGY_EVENTS,
    CH_WALLET_INTEL,
    CH_MARKET_DISCOVERY,
    CH_COPYTRADE,
    CH_CRAWLER_TRIGGER,
    CH_DISCOVERY_CANDIDATE,
]

# Snapshot keys (read on bootstrap via GET, not pub/sub)
KEY_REGIME_SNAPSHOT = "crank:regime:snapshot"
KEY_RISK_SNAPSHOT = "crank:risk:snapshot"
KEY_MARKETS = "crank:markets"
KEY_COPYTRADE_STATE = "crank:copytrade:state"
KEY_WALLET_INTEL_RECENT = "crank:wallet_intel:recent"
KEY_DISCOVERY_CANDIDATES = "crank:discovery:candidates"


class DragonflyBridge:
    """Thread-safe bridge that publishes events to Dragonfly pub/sub."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._client: Any = None
        self._lock = threading.Lock()
        self._connect()

    def _connect(self) -> None:
        try:
            import redis as redis_lib
            self._client = redis_lib.Redis.from_url(
                self._url,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
            )
            # Test connection
            self._client.ping()
            logger.info("[dragonfly] connected to %s", self._url)
        except Exception as exc:
            logger.warning("[dragonfly] connection failed: %s — events will not be published", exc)
            self._client = None

    def publish_event(self, event: "Event") -> None:
        """Publish an event to Dragonfly. Fire-and-forget."""
        if self._client is None:
            return
        try:
            payload = json.dumps(event.to_dict(), default=str)
            self._client.publish(CH_MENTAT_EVENTS, payload)
        except Exception as exc:
            logger.warning("[dragonfly] publish failed: %s", exc)
            # Try to reconnect for next time
            with self._lock:
                self._connect()

    def close(self) -> None:
        """Close the Redis connection."""
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_bridge: DragonflyBridge | None = None
_bridge_lock = threading.Lock()


def get_dragonfly_bridge() -> DragonflyBridge | None:
    """Return the global Dragonfly bridge, or None if not initialized."""
    return _bridge


def init_dragonfly_bridge(url: str | None = None) -> DragonflyBridge | None:
    """Initialize the global Dragonfly bridge (idempotent).

    Uses DRAGONFLY_URL env var if url is not provided.
    Returns None if no URL is configured (Dragonfly is optional).
    """
    global _bridge
    resolved_url = url or os.environ.get("DRAGONFLY_URL")
    if not resolved_url:
        logger.info("[dragonfly] DRAGONFLY_URL not set — bridge disabled")
        return None
    with _bridge_lock:
        if _bridge is None:
            _bridge = DragonflyBridge(resolved_url)
        return _bridge


def reset_dragonfly_bridge() -> None:
    """Reset the global bridge (for tests)."""
    global _bridge
    with _bridge_lock:
        if _bridge is not None:
            _bridge.close()
        _bridge = None
