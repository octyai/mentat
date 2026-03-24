"""In-process event bus with ring buffer and subscriber management."""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterator
from uuid import uuid4

from mentat.api.middleware import request_id_var

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """All event types emitted by Mentat subsystems."""

    TRADE_INGESTED = "trade.ingested"
    TRADE_SETTLED = "trade.settled"
    DRIFT_ALERT = "drift.alert"
    RETRAIN_REQUESTED = "retrain.requested"
    RETRAIN_APPROVED = "retrain.approved"
    RETRAIN_STAGE_CHANGED = "retrain.stage_changed"
    RETRAIN_COMPLETED = "retrain.completed"
    RETRAIN_FAILED = "retrain.failed"
    PROMOTION_DECIDED = "promotion.decided"
    PROMOTION_ROLLED_BACK = "promotion.rolled_back"
    AB_TEST_COMPLETED = "ab_test.completed"
    SCHEDULER_JOB_COMPLETED = "scheduler.job_completed"
    SCHEDULER_JOB_FAILED = "scheduler.job_failed"
    SNAPSHOT_AGGREGATED = "snapshot.aggregated"
    MODEL_EXPORTED = "model.exported"
    ONLINE_LEARNING_TRIGGERED = "online_learning.triggered"
    ONLINE_LEARNING_COMPLETED = "online_learning.completed"
    ONLINE_LEARNING_DRIFT_DETECTED = "online_learning.drift_detected"
    FEATURE_REGISTERED = "feature.registered"
    FEATURE_UPDATED = "feature.updated"
    FEATURE_DEPRECATED = "feature.deprecated"
    FEATURE_COMPUTED = "feature.computed"
    FEATURE_SLA_BREACH = "feature.sla_breach"

    # Copy-trading events
    LEADER_DISCOVERED = "leader.discovered"
    REBALANCE_TRIGGERED = "rebalance.triggered"
    REBALANCE_COMPLETED = "rebalance.completed"

    # Research module events
    RESEARCH_INDEXER_COMPLETED = "research.indexer.completed"
    RESEARCH_INDEXER_FAILED = "research.indexer.failed"
    RESEARCH_ANALYSIS_COMPLETED = "research.analysis.completed"
    RESEARCH_ANALYSIS_FAILED = "research.analysis.failed"

    # Heartbeat (keeps SSE subscribers aware the connection is alive)
    HEARTBEAT = "system.heartbeat"

    # Crank-sourced events (received via Dragonfly subscription)
    CRANK_ORDER_FILL = "crank.order_fill"
    CRANK_ORDER_REJECT = "crank.order_reject"
    CRANK_ORDER_SETTLEMENT = "crank.order_settlement"
    CRANK_REGIME_CHANGED = "crank.regime_changed"
    CRANK_RISK_CHANGED = "crank.risk_changed"
    CRANK_STRATEGY_EVENT = "crank.strategy_event"
    CRANK_WALLET_INTEL = "crank.wallet_intel"
    CRANK_MARKET_DISCOVERY = "crank.market_discovery"


@dataclass
class Event:
    """Immutable event published through the bus."""

    event_id: str
    event_type: EventType
    timestamp: str
    correlation_id: str
    payload: dict

    def to_dict(self) -> dict:
        d = asdict(self)
        d["event_type"] = self.event_type.value
        return d


class EventSubscription:
    """Per-subscriber queue with optional type filtering and iteration."""

    def __init__(
        self,
        sub_id: str,
        filter_types: set[EventType] | None = None,
        maxsize: int = 10_000,
        source: str = "anonymous",
        metadata: dict[str, Any] | None = None,
        max_drops: int = 0,
    ) -> None:
        self.sub_id = sub_id
        self.filter_types = filter_types
        self.source = source
        self.metadata = dict(metadata or {})
        self.created_at = datetime.now(timezone.utc).isoformat()
        self._queue: queue.Queue[Event | None] = queue.Queue(maxsize=maxsize)
        self._closed = False
        self._max_drops = max_drops
        self._stats_lock = threading.Lock()
        self._events_enqueued = 0
        self._events_consumed = 0
        self._events_dropped = 0
        self._last_enqueued_at: str | None = None
        self._last_consumed_at: str | None = None
        self._last_dropped_at: str | None = None
        self._closed_at: str | None = None

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    def put(self, event: Event) -> None:
        """Enqueue event if it passes the filter. Evicts oldest on overflow."""
        if self._closed:
            return
        if self.filter_types and event.event_type not in self.filter_types:
            return
        try:
            self._queue.put_nowait(event)
            with self._stats_lock:
                self._events_enqueued += 1
                self._last_enqueued_at = self._now_iso()
        except queue.Full:
            # Ring-buffer: discard oldest event to make room for the newest
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            enqueued = False
            try:
                self._queue.put_nowait(event)
                enqueued = True
            except queue.Full:
                pass  # lost race, acceptable
            should_auto_close = False
            with self._stats_lock:
                self._events_dropped += 1
                self._last_dropped_at = self._now_iso()
                if enqueued:
                    self._events_enqueued += 1
                    self._last_enqueued_at = self._now_iso()
                if self._max_drops > 0 and self._events_dropped >= self._max_drops:
                    should_auto_close = True
            try:
                from mentat.api.prometheus import EVENT_BUS_DROPPED

                EVENT_BUS_DROPPED.labels(
                    source=self.source,
                    event_type=event.event_type.value,
                ).inc()
            except Exception:
                pass
            if should_auto_close:
                self._closed = True
                with self._stats_lock:
                    self._closed_at = self._closed_at or self._now_iso()
                logger.warning(
                    "subscriber %s (source=%s) auto-closed after %d drops "
                    "(max_drops=%d)",
                    self.sub_id,
                    self.source,
                    self._events_dropped,
                    self._max_drops,
                )
                return
            if self._events_dropped % 100 == 1:
                logger.warning(
                    "subscriber %s (source=%s) queue full, evicting oldest "
                    "(total_dropped=%d)",
                    self.sub_id,
                    self.source,
                    self._events_dropped,
                )

    def get(self, timeout: float | None = None) -> Event | None:
        """Get next event, blocking up to *timeout* seconds. Returns None on close/timeout."""
        try:
            item = self._queue.get(timeout=timeout)
            if item is None:
                self._closed = True
                with self._stats_lock:
                    self._closed_at = self._closed_at or self._now_iso()
            else:
                with self._stats_lock:
                    self._events_consumed += 1
                    self._last_consumed_at = self._now_iso()
            return item
        except queue.Empty:
            return None

    def close(self) -> None:
        """Signal the subscriber to stop iterating."""
        self._closed = True
        with self._stats_lock:
            self._closed_at = self._closed_at or self._now_iso()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass

    @property
    def closed(self) -> bool:
        return self._closed

    def drain(self, max_batch: int = 64, timeout: float | None = None) -> list[Event] | None:
        """Drain up to *max_batch* events. Returns ``None`` on close/timeout."""
        first = self.get(timeout=timeout)
        if first is None:
            return None
        events = [first]
        while len(events) < max_batch:
            try:
                item = self._queue.get_nowait()
                if item is None:
                    self._closed = True
                    with self._stats_lock:
                        self._closed_at = self._closed_at or self._now_iso()
                    break
                with self._stats_lock:
                    self._events_consumed += 1
                    self._last_consumed_at = self._now_iso()
                events.append(item)
            except queue.Empty:
                break
        return events

    def get_stats(self) -> dict[str, Any]:
        with self._stats_lock:
            filter_types = (
                sorted(event_type.value for event_type in self.filter_types)
                if self.filter_types
                else None
            )
            return {
                "sub_id": self.sub_id,
                "source": self.source,
                "metadata": dict(self.metadata),
                "created_at": self.created_at,
                "closed": self._closed,
                "closed_at": self._closed_at,
                "filter_types": filter_types,
                "queue_size": self._queue.qsize(),
                "maxsize": self._queue.maxsize,
                "max_drops": self._max_drops,
                "events_enqueued": self._events_enqueued,
                "events_consumed": self._events_consumed,
                "events_dropped": self._events_dropped,
                "last_enqueued_at": self._last_enqueued_at,
                "last_consumed_at": self._last_consumed_at,
                "last_dropped_at": self._last_dropped_at,
            }

    def __iter__(self) -> Iterator[Event]:
        while not self._closed:
            event = self.get(timeout=1.0)
            if event is None and self._closed:
                break
            if event is not None:
                yield event


class EventBus:
    """Thread-safe in-process event bus with ring buffer history."""

    def __init__(self, history_size: int = 5000) -> None:
        from collections import deque

        self._history: deque[Event] = deque(maxlen=history_size)
        self._subscribers: dict[str, EventSubscription] = {}
        self._lock = threading.Lock()

    def publish(self, event_type: EventType, payload: dict | None = None) -> Event:
        """Create and publish an event to all subscribers."""
        correlation_id = request_id_var.get("")
        event = Event(
            event_id=str(uuid4()),
            event_type=event_type,
            timestamp=datetime.now(timezone.utc).isoformat(),
            correlation_id=correlation_id,
            payload=payload or {},
        )
        with self._lock:
            self._history.append(event)
            # Reap closed subscribers
            stale = [sid for sid, s in self._subscribers.items() if s.closed]
            for sid in stale:
                self._subscribers.pop(sid, None)
            subs = list(self._subscribers.values())
        try:
            from mentat.api.prometheus import EVENT_BUS_PUBLISHED
            EVENT_BUS_PUBLISHED.labels(event_type=event.event_type.value).inc()
        except Exception:
            pass
        for sub in subs:
            sub.put(event)
        # Dual-write to Dragonfly if bridge is configured
        try:
            from mentat.api.dragonfly import get_dragonfly_bridge
            bridge = get_dragonfly_bridge()
            if bridge is not None:
                bridge.publish_event(event)
        except Exception:
            pass  # Never block on Dragonfly failures
        return event

    def subscribe(
        self,
        filter_types: set[EventType] | None = None,
        maxsize: int = 10_000,
        source: str = "anonymous",
        metadata: dict[str, Any] | None = None,
        max_drops: int = 0,
    ) -> EventSubscription:
        """Create a new subscription, optionally filtering by event types."""
        sub_id = str(uuid4())
        sub = EventSubscription(
            sub_id=sub_id,
            filter_types=filter_types,
            maxsize=maxsize,
            source=source,
            metadata=metadata,
            max_drops=max_drops,
        )
        with self._lock:
            self._subscribers[sub_id] = sub
        try:
            from mentat.api.prometheus import EVENT_BUS_SUBSCRIBERS
            EVENT_BUS_SUBSCRIBERS.inc()
        except Exception:
            pass
        return sub

    def unsubscribe(self, sub: EventSubscription) -> None:
        """Remove and close a subscription."""
        sub.close()
        with self._lock:
            self._subscribers.pop(sub.sub_id, None)
        try:
            from mentat.api.prometheus import EVENT_BUS_SUBSCRIBERS
            EVENT_BUS_SUBSCRIBERS.dec()
        except Exception:
            pass

    def get_history(
        self,
        event_types: set[EventType] | None = None,
        limit: int = 50,
        since_id: str | None = None,
    ) -> list[Event]:
        """Replay events from the ring buffer, optionally filtered."""
        with self._lock:
            events = list(self._history)
        # If since_id provided, skip up to and including that event
        if since_id:
            idx = None
            for i, e in enumerate(events):
                if e.event_id == since_id:
                    idx = i
                    break
            if idx is not None:
                events = events[idx + 1 :]
            else:
                events = []
        if event_types:
            events = [e for e in events if e.event_type in event_types]
        return events[-limit:] if len(events) > limit else events

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def get_subscriber_stats(self) -> list[dict[str, Any]]:
        with self._lock:
            subscribers = list(self._subscribers.values())
        return [sub.get_stats() for sub in subscribers]

    @property
    def history_size(self) -> int:
        with self._lock:
            return len(self._history)


# ---------------------------------------------------------------------------
# Singleton accessor — matches lazy-init pattern in app.py
# ---------------------------------------------------------------------------

_event_bus: EventBus | None = None
_bus_lock = threading.Lock()


def get_event_bus() -> EventBus | None:
    """Return the global event bus, or None if not initialized."""
    return _event_bus


def init_event_bus(history_size: int = 5000) -> EventBus:
    """Initialize the global event bus (idempotent)."""
    global _event_bus
    with _bus_lock:
        if _event_bus is None:
            _event_bus = EventBus(history_size=history_size)
            logger.info("event bus initialized (history_size=%d)", history_size)
        return _event_bus


def reset_event_bus() -> None:
    """Reset the global event bus (for tests)."""
    global _event_bus
    with _bus_lock:
        _event_bus = None
