"""Dragonfly subscriber — consumes Crank channels and routes to Mentat subsystems.

Subscribes to 7 Crank pub/sub channels, dispatches incoming messages to
channel-specific handlers, and maintains a thread-safe CrankStateCache
of latest Crank state (regime, risk, markets, copytrade, wallet intel).

Usage:
    from mentat.api.dragonfly_subscriber import (
        init_dragonfly_subscriber,
        get_dragonfly_subscriber,
        get_crank_state_cache,
    )

    subscriber = init_dragonfly_subscriber()
    if subscriber is not None:
        subscriber.bootstrap_snapshots()
        subscriber.start()
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import deque
from typing import Any, Protocol

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# CrankStateCache — thread-safe in-memory cache of latest Crank state
# ---------------------------------------------------------------------------


class CrankStateCache:
    """Thread-safe cache of latest Crank state received via Dragonfly."""

    def __init__(self, wallet_intel_maxlen: int = 100) -> None:
        self._lock = threading.Lock()
        self._regime: dict[str, Any] | None = None
        self._risk: dict[str, Any] | None = None
        self._markets: dict[str, Any] | None = None
        self._copytrade: dict[str, Any] | None = None
        self._wallet_intel: deque[dict[str, Any]] = deque(maxlen=wallet_intel_maxlen)
        self._last_updated: dict[str, float] = {}

    def get_regime(self) -> dict[str, Any] | None:
        with self._lock:
            return self._regime

    def set_regime(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._regime = data
            self._last_updated["regime"] = time.time()

    def get_risk(self) -> dict[str, Any] | None:
        with self._lock:
            return self._risk

    def set_risk(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._risk = data
            self._last_updated["risk"] = time.time()

    def get_markets(self) -> dict[str, Any] | None:
        with self._lock:
            return self._markets

    def set_markets(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._markets = data
            self._last_updated["markets"] = time.time()

    def get_copytrade(self) -> dict[str, Any] | None:
        with self._lock:
            return self._copytrade

    def set_copytrade(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._copytrade = data
            self._last_updated["copytrade"] = time.time()

    def get_wallet_intel_recent(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._wallet_intel)

    def append_wallet_intel(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._wallet_intel.append(data)
            self._last_updated["wallet_intel"] = time.time()

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            return {
                "regime": self._regime,
                "risk": self._risk,
                "markets": self._markets,
                "copytrade": self._copytrade,
                "wallet_intel_recent": list(self._wallet_intel),
                "last_updated": dict(self._last_updated),
            }


# ---------------------------------------------------------------------------
# ChannelHandler protocol and implementations
# ---------------------------------------------------------------------------


class ChannelHandler(Protocol):
    """Protocol for Dragonfly channel message handlers."""

    def handle(self, data: dict[str, Any]) -> None: ...


class OrdersHandler:
    """Handles crank:orders — discriminates on payload `type` field."""

    def handle(self, data: dict[str, Any]) -> None:
        msg_type = data.get("type", "")
        if msg_type == "fill":
            self._handle_fill(data)
        elif msg_type == "settlement":
            self._handle_settlement(data)
        elif msg_type == "reject":
            self._handle_reject(data)
        else:
            logger.debug("[dragonfly-sub] orders: unknown type=%s", msg_type)

    def _handle_fill(self, data: dict[str, Any]) -> None:
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_ORDER_FILL, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] orders fill event emit failed: %s", exc)

    def _handle_settlement(self, data: dict[str, Any]) -> None:
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_ORDER_SETTLEMENT, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] orders settlement event emit failed: %s", exc)

    def _handle_reject(self, data: dict[str, Any]) -> None:
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_ORDER_REJECT, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] orders reject event emit failed: %s", exc)


class RegimeHandler:
    """Handles crank:regime — updates CrankStateCache and emits event."""

    def __init__(self, cache: CrankStateCache) -> None:
        self._cache = cache

    def handle(self, data: dict[str, Any]) -> None:
        self._cache.set_regime(data)
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_REGIME_CHANGED, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] regime event emit failed: %s", exc)


class RiskHandler:
    """Handles crank:risk — updates CrankStateCache and emits event."""

    def __init__(self, cache: CrankStateCache) -> None:
        self._cache = cache

    def handle(self, data: dict[str, Any]) -> None:
        self._cache.set_risk(data)
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_RISK_CHANGED, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] risk event emit failed: %s", exc)


class StrategyEventsHandler:
    """Handles crank:strategy_events — emits CRANK_STRATEGY_EVENT."""

    def handle(self, data: dict[str, Any]) -> None:
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_STRATEGY_EVENT, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] strategy event emit failed: %s", exc)


class WalletIntelHandler:
    """Handles crank:wallet_intel — appends to cache and emits event."""

    def __init__(self, cache: CrankStateCache) -> None:
        self._cache = cache

    def handle(self, data: dict[str, Any]) -> None:
        self._cache.append_wallet_intel(data)
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_WALLET_INTEL, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] wallet intel event emit failed: %s", exc)


class MarketDiscoveryHandler:
    """Handles crank:market_discovery — updates cache and emits event."""

    def __init__(self, cache: CrankStateCache) -> None:
        self._cache = cache

    def handle(self, data: dict[str, Any]) -> None:
        self._cache.set_markets(data)
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.CRANK_MARKET_DISCOVERY, data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] market discovery event emit failed: %s", exc)


class CopytradeHandler:
    """Handles crank:copytrade — updates cache state."""

    def __init__(self, cache: CrankStateCache) -> None:
        self._cache = cache

    def handle(self, data: dict[str, Any]) -> None:
        self._cache.set_copytrade(data)


class CrawlerTriggerHandler:
    """Handles crank:crawler:trigger_scan — runs a discovery scan in a background thread.

    The scan is debounced: if a scan is already running, the trigger is ignored.
    After the scan completes, results are published back to Dragonfly.
    """

    def __init__(self) -> None:
        self._scan_lock = threading.Lock()
        self._scanning = False

    def handle(self, data: dict[str, Any]) -> None:
        with self._scan_lock:
            if self._scanning:
                logger.info("[dragonfly-sub] crawler trigger ignored — scan already in progress")
                return
            self._scanning = True

        thread = threading.Thread(
            target=self._run_scan,
            name="crawler-trigger-scan",
            daemon=True,
        )
        thread.start()

    def _run_scan(self) -> None:
        try:
            from mentat.api.singletons import _get_discovery_pipeline
            pipeline = _get_discovery_pipeline()
            pipeline.run_scan()
        except Exception as exc:
            logger.warning("[dragonfly-sub] crawler trigger scan failed: %s", exc)
        finally:
            with self._scan_lock:
                self._scanning = False


class DiscoveryCandidateHandler:
    """Handles crank:discovery:new_candidate — scores tier S/A candidates immediately.

    Runs scoring in a background thread to avoid blocking the subscriber loop.
    """

    def handle(self, data: dict[str, Any]) -> None:
        tier = data.get("tier", "")
        if tier not in ("S", "A"):
            return

        thread = threading.Thread(
            target=self._score,
            args=(data,),
            name="rtds-immediate-score",
            daemon=True,
        )
        thread.start()

    def _score(self, data: dict[str, Any]) -> None:
        try:
            from mentat.polymarket.rtds_candidate_scorer import get_rtds_scorer
            scorer = get_rtds_scorer()
            scorer.score_immediate(data)
        except Exception as exc:
            logger.warning("[dragonfly-sub] RTDS immediate scoring failed: %s", exc)


# ---------------------------------------------------------------------------
# DragonflySubscriber — background daemon thread
# ---------------------------------------------------------------------------


class DragonflySubscriber:
    """Background subscriber that listens to Crank Dragonfly channels.

    Follows the GovernanceEventBridge / AlertingPipeline daemon-thread pattern.
    Uses Redis pub/sub (Dragonfly-compatible) with exponential backoff reconnect.
    """

    def __init__(
        self,
        url: str,
        channels: list[str] | None = None,
        state_cache: CrankStateCache | None = None,
    ) -> None:
        from mentat.api.dragonfly import ALL_CRANK_CHANNELS

        self._url = url
        self._channels = channels or list(ALL_CRANK_CHANNELS)
        self._cache = state_cache or CrankStateCache()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        # Stats
        self._stats_lock = threading.Lock()
        self._messages_received = 0
        self._messages_handled = 0
        self._messages_failed = 0
        self._reconnects = 0
        self._per_channel_counts: dict[str, int] = {}

        # Build handler map
        self._handlers: dict[str, ChannelHandler] = self._build_handlers()

    def _build_handlers(self) -> dict[str, ChannelHandler]:
        from mentat.api.dragonfly import (
            CH_COPYTRADE,
            CH_CRAWLER_TRIGGER,
            CH_DISCOVERY_CANDIDATE,
            CH_MARKET_DISCOVERY,
            CH_ORDERS,
            CH_REGIME,
            CH_RISK,
            CH_STRATEGY_EVENTS,
            CH_WALLET_INTEL,
        )

        return {
            CH_ORDERS: OrdersHandler(),
            CH_REGIME: RegimeHandler(self._cache),
            CH_RISK: RiskHandler(self._cache),
            CH_STRATEGY_EVENTS: StrategyEventsHandler(),
            CH_WALLET_INTEL: WalletIntelHandler(self._cache),
            CH_MARKET_DISCOVERY: MarketDiscoveryHandler(self._cache),
            CH_COPYTRADE: CopytradeHandler(self._cache),
            CH_CRAWLER_TRIGGER: CrawlerTriggerHandler(),
            CH_DISCOVERY_CANDIDATE: DiscoveryCandidateHandler(),
        }

    @property
    def state_cache(self) -> CrankStateCache:
        return self._cache

    def bootstrap_snapshots(self) -> None:
        """Read snapshot keys from Dragonfly to seed CrankStateCache.

        Uses a separate, non-subscriber Redis connection (pub/sub is modal).
        """
        from mentat.api.dragonfly import (
            KEY_COPYTRADE_STATE,
            KEY_MARKETS,
            KEY_REGIME_SNAPSHOT,
            KEY_RISK_SNAPSHOT,
            KEY_WALLET_INTEL_RECENT,
        )

        try:
            import redis as redis_lib

            client = redis_lib.Redis.from_url(
                self._url,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
            )
        except Exception as exc:
            logger.warning("[dragonfly-sub] bootstrap: cannot connect: %s", exc)
            return

        try:
            key_setter_map: list[tuple[str, Any]] = [
                (KEY_REGIME_SNAPSHOT, self._cache.set_regime),
                (KEY_RISK_SNAPSHOT, self._cache.set_risk),
                (KEY_MARKETS, self._cache.set_markets),
                (KEY_COPYTRADE_STATE, self._cache.set_copytrade),
            ]
            for key, setter in key_setter_map:
                try:
                    raw = client.get(key)
                    if raw:
                        setter(json.loads(raw))
                        logger.info("[dragonfly-sub] bootstrapped %s", key)
                except Exception as exc:
                    logger.warning("[dragonfly-sub] bootstrap %s failed: %s", key, exc)

            # Wallet intel: stored as a JSON list
            try:
                raw = client.get(KEY_WALLET_INTEL_RECENT)
                if raw:
                    items = json.loads(raw)
                    if isinstance(items, list):
                        for item in items:
                            self._cache.append_wallet_intel(item)
                    logger.info("[dragonfly-sub] bootstrapped %s (%d items)", KEY_WALLET_INTEL_RECENT, len(items) if isinstance(items, list) else 0)
            except Exception as exc:
                logger.warning("[dragonfly-sub] bootstrap %s failed: %s", KEY_WALLET_INTEL_RECENT, exc)
        finally:
            try:
                client.close()
            except Exception:
                pass

    def start(self) -> None:
        """Start the subscriber background thread (idempotent)."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="dragonfly-subscriber",
            daemon=True,
        )
        self._thread.start()
        logger.info("[dragonfly-sub] started (channels=%s)", self._channels)

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the subscriber (idempotent)."""
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None
        logger.info("[dragonfly-sub] stopped")

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _run_loop(self) -> None:
        """Main subscriber loop with exponential backoff reconnect."""
        backoff = 1.0
        max_backoff = 30.0

        while not self._stop.is_set():
            try:
                import redis as redis_lib

                client = redis_lib.Redis.from_url(
                    self._url,
                    decode_responses=True,
                    socket_connect_timeout=5,
                )
                pubsub = client.pubsub()
                pubsub.subscribe(*self._channels)
                logger.info("[dragonfly-sub] subscribed to %d channels", len(self._channels))
                backoff = 1.0  # Reset on successful connect

                for message in pubsub.listen():
                    if self._stop.is_set():
                        break
                    if message["type"] != "message":
                        continue
                    channel = message["channel"]
                    raw_data = message["data"]
                    self._dispatch(channel, raw_data)

                pubsub.close()
                client.close()

            except Exception as exc:
                if self._stop.is_set():
                    break
                with self._stats_lock:
                    self._reconnects += 1
                try:
                    from mentat.api.prometheus import DRAGONFLY_SUBSCRIBER_RECONNECTS
                    DRAGONFLY_SUBSCRIBER_RECONNECTS.inc()
                except Exception:
                    pass
                logger.warning(
                    "[dragonfly-sub] connection lost: %s — reconnecting in %.1fs",
                    exc,
                    backoff,
                )
                self._stop.wait(backoff)
                backoff = min(backoff * 2, max_backoff)

    def _dispatch(self, channel: str, raw_data: str) -> None:
        """Parse JSON and route to the appropriate handler."""
        with self._stats_lock:
            self._messages_received += 1
            self._per_channel_counts[channel] = self._per_channel_counts.get(channel, 0) + 1

        try:
            from mentat.api.prometheus import DRAGONFLY_MESSAGES_RECEIVED
            DRAGONFLY_MESSAGES_RECEIVED.labels(channel=channel).inc()
        except Exception:
            pass

        try:
            data = json.loads(raw_data)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("[dragonfly-sub] bad JSON on %s: %s", channel, exc)
            with self._stats_lock:
                self._messages_failed += 1
            return

        handler = self._handlers.get(channel)
        if handler is None:
            logger.debug("[dragonfly-sub] no handler for channel %s", channel)
            with self._stats_lock:
                self._messages_failed += 1
            return

        try:
            handler.handle(data)
            with self._stats_lock:
                self._messages_handled += 1
        except Exception as exc:
            logger.warning("[dragonfly-sub] handler error on %s: %s", channel, exc)
            with self._stats_lock:
                self._messages_failed += 1

    def get_stats(self) -> dict[str, Any]:
        with self._stats_lock:
            return {
                "running": self.running,
                "messages_received": self._messages_received,
                "messages_handled": self._messages_handled,
                "messages_failed": self._messages_failed,
                "reconnects": self._reconnects,
                "channels": list(self._channels),
                "per_channel_counts": dict(self._per_channel_counts),
            }


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_subscriber: DragonflySubscriber | None = None
_subscriber_lock = threading.Lock()


def get_dragonfly_subscriber() -> DragonflySubscriber | None:
    """Return the global Dragonfly subscriber, or None if not initialized."""
    return _subscriber


def init_dragonfly_subscriber(
    url: str | None = None,
    channels: list[str] | None = None,
) -> DragonflySubscriber | None:
    """Initialize the global Dragonfly subscriber (idempotent).

    Uses DRAGONFLY_URL env var if url is not provided.
    Channels can be filtered via MENTAT_DRAGONFLY_SUBSCRIBE_CHANNELS env var
    (comma-separated list of channel names).
    Returns None if no URL is configured.
    """
    global _subscriber
    resolved_url = url or os.environ.get("DRAGONFLY_URL")
    if not resolved_url:
        logger.info("[dragonfly-sub] DRAGONFLY_URL not set — subscriber disabled")
        return None

    # Resolve channels from env if not passed explicitly
    if channels is None:
        env_channels = os.environ.get("MENTAT_DRAGONFLY_SUBSCRIBE_CHANNELS")
        if env_channels:
            channels = [ch.strip() for ch in env_channels.split(",") if ch.strip()]

    with _subscriber_lock:
        if _subscriber is None:
            _subscriber = DragonflySubscriber(
                url=resolved_url,
                channels=channels,
            )
        return _subscriber


def get_crank_state_cache() -> CrankStateCache | None:
    """Convenience accessor for the CrankStateCache from the global subscriber."""
    sub = _subscriber
    return sub.state_cache if sub is not None else None


def reset_dragonfly_subscriber() -> None:
    """Stop and reset the global subscriber (for shutdown / tests)."""
    global _subscriber
    with _subscriber_lock:
        if _subscriber is not None:
            _subscriber.stop()
        _subscriber = None
