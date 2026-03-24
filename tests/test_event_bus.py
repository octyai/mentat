"""Tests for the in-process event bus (M-PRD-056)."""

from __future__ import annotations

import threading
import time

from mentat.api.event_bus import (
    Event,
    EventBus,
    EventSubscription,
    EventType,
    get_event_bus,
    init_event_bus,
    reset_event_bus,
)
from mentat.api.middleware import request_id_var


# ---------------------------------------------------------------------------
# EventType enum
# ---------------------------------------------------------------------------


def test_event_type_has_39_members() -> None:
    assert len(EventType) == 39


def test_event_type_values_are_dotted() -> None:
    for et in EventType:
        assert "." in et.value


# ---------------------------------------------------------------------------
# Event dataclass
# ---------------------------------------------------------------------------


def test_event_to_dict() -> None:
    e = Event(
        event_id="e1",
        event_type=EventType.DRIFT_ALERT,
        timestamp="2026-01-01T00:00:00+00:00",
        correlation_id="req-1",
        payload={"model_id": "m1"},
    )
    d = e.to_dict()
    assert d["event_type"] == "drift.alert"
    assert d["event_id"] == "e1"
    assert d["payload"]["model_id"] == "m1"


# ---------------------------------------------------------------------------
# EventBus — publish / subscribe
# ---------------------------------------------------------------------------


def test_publish_returns_event() -> None:
    bus = EventBus()
    event = bus.publish(EventType.TRADE_INGESTED, {"trade_id": "t1"})
    assert isinstance(event, Event)
    assert event.event_type == EventType.TRADE_INGESTED
    assert event.payload["trade_id"] == "t1"
    assert event.event_id  # non-empty uuid


def test_subscribe_receives_published_events() -> None:
    bus = EventBus()
    sub = bus.subscribe()
    bus.publish(EventType.TRADE_INGESTED, {"n": 1})
    bus.publish(EventType.DRIFT_ALERT, {"n": 2})
    e1 = sub.get(timeout=1)
    e2 = sub.get(timeout=1)
    assert e1 is not None and e1.payload["n"] == 1
    assert e2 is not None and e2.payload["n"] == 2


def test_subscribe_with_filter() -> None:
    bus = EventBus()
    sub = bus.subscribe(filter_types={EventType.DRIFT_ALERT})
    bus.publish(EventType.TRADE_INGESTED)
    bus.publish(EventType.DRIFT_ALERT, {"severity": "critical"})
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.DRIFT_ALERT
    # No second event should be available
    e2 = sub.get(timeout=0.1)
    assert e2 is None


def test_unsubscribe_removes_subscriber() -> None:
    bus = EventBus()
    sub = bus.subscribe()
    assert bus.subscriber_count == 1
    bus.unsubscribe(sub)
    assert bus.subscriber_count == 0
    assert sub.closed


# ---------------------------------------------------------------------------
# EventSubscription
# ---------------------------------------------------------------------------


def test_subscription_iter() -> None:
    bus = EventBus()
    sub = bus.subscribe()
    bus.publish(EventType.TRADE_INGESTED, {"i": 0})
    bus.publish(EventType.TRADE_SETTLED, {"i": 1})

    # Close after a short delay so __iter__ terminates
    def _close():
        time.sleep(0.3)
        sub.close()

    t = threading.Thread(target=_close, daemon=True)
    t.start()

    collected = list(sub)
    assert len(collected) >= 2
    t.join(timeout=2)


def test_subscription_overflow_evicts_oldest() -> None:
    sub = EventSubscription(sub_id="s1", maxsize=2, source="test")
    e1 = Event("e1", EventType.TRADE_INGESTED, "ts", "", {})
    e2 = Event("e2", EventType.TRADE_INGESTED, "ts", "", {})
    e3 = Event("e3", EventType.TRADE_INGESTED, "ts", "", {})
    sub.put(e1)
    sub.put(e2)
    sub.put(e3)  # evicts e1, enqueues e3
    got1 = sub.get(timeout=0.1)
    got2 = sub.get(timeout=0.1)
    assert got1 is not None and got1.event_id == "e2"
    assert got2 is not None and got2.event_id == "e3"
    assert sub.get(timeout=0.1) is None  # nothing left
    stats = sub.get_stats()
    assert stats["events_dropped"] == 1
    assert stats["source"] == "test"


def test_subscription_close_unblocks_get() -> None:
    sub = EventSubscription(sub_id="s1")

    def _close():
        time.sleep(0.1)
        sub.close()

    t = threading.Thread(target=_close, daemon=True)
    t.start()
    result = sub.get(timeout=2)
    assert result is None
    assert sub.closed
    t.join(timeout=2)


def test_bus_exposes_subscriber_stats() -> None:
    bus = EventBus()
    sub = bus.subscribe(
        filter_types={EventType.DRIFT_ALERT},
        source="debug",
        metadata={"client_host": "127.0.0.1"},
        maxsize=1,
    )
    bus.publish(EventType.DRIFT_ALERT, {"n": 1})
    bus.publish(EventType.DRIFT_ALERT, {"n": 2})
    stats = bus.get_subscriber_stats()
    assert len(stats) == 1
    assert stats[0]["source"] == "debug"
    assert stats[0]["metadata"]["client_host"] == "127.0.0.1"
    assert stats[0]["events_enqueued"] == 2
    assert stats[0]["events_dropped"] == 1
    bus.unsubscribe(sub)


# ---------------------------------------------------------------------------
# Ring buffer / get_history
# ---------------------------------------------------------------------------


def test_ring_buffer_limits_size() -> None:
    bus = EventBus(history_size=5)
    for i in range(10):
        bus.publish(EventType.TRADE_INGESTED, {"i": i})
    assert bus.history_size == 5
    history = bus.get_history()
    assert len(history) == 5
    assert history[0].payload["i"] == 5  # oldest kept


def test_get_history_filter_by_type() -> None:
    bus = EventBus()
    bus.publish(EventType.TRADE_INGESTED)
    bus.publish(EventType.DRIFT_ALERT)
    bus.publish(EventType.TRADE_SETTLED)
    history = bus.get_history(event_types={EventType.DRIFT_ALERT})
    assert len(history) == 1
    assert history[0].event_type == EventType.DRIFT_ALERT


def test_get_history_since_id() -> None:
    bus = EventBus()
    e1 = bus.publish(EventType.TRADE_INGESTED, {"i": 1})
    bus.publish(EventType.TRADE_INGESTED, {"i": 2})
    bus.publish(EventType.TRADE_INGESTED, {"i": 3})
    history = bus.get_history(since_id=e1.event_id)
    assert len(history) == 2
    assert history[0].payload["i"] == 2


def test_get_history_limit() -> None:
    bus = EventBus()
    for i in range(20):
        bus.publish(EventType.TRADE_INGESTED, {"i": i})
    history = bus.get_history(limit=5)
    assert len(history) == 5
    # Should be the last 5 events
    assert history[0].payload["i"] == 15


# ---------------------------------------------------------------------------
# Correlation ID propagation
# ---------------------------------------------------------------------------


def test_correlation_id_propagated() -> None:
    bus = EventBus()
    token = request_id_var.set("req-abc")
    try:
        event = bus.publish(EventType.DRIFT_ALERT)
        assert event.correlation_id == "req-abc"
    finally:
        request_id_var.reset(token)


# ---------------------------------------------------------------------------
# Concurrency
# ---------------------------------------------------------------------------


def test_concurrent_publish_subscribe() -> None:
    bus = EventBus()
    sub = bus.subscribe()
    n = 100
    barrier = threading.Barrier(n)

    def _publish(idx: int):
        barrier.wait()
        bus.publish(EventType.TRADE_INGESTED, {"idx": idx})

    threads = [threading.Thread(target=_publish, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    received = []
    for _ in range(n):
        e = sub.get(timeout=2)
        if e:
            received.append(e)
    assert len(received) == n
    assert bus.history_size == n


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------


def test_singleton_init_and_reset() -> None:
    reset_event_bus()
    assert get_event_bus() is None
    bus = init_event_bus(history_size=100)
    assert get_event_bus() is bus
    bus2 = init_event_bus(history_size=200)  # idempotent
    assert bus2 is bus
    reset_event_bus()
    assert get_event_bus() is None

# ---------------------------------------------------------------------------
# Auto-close on drop threshold (max_drops)
# ---------------------------------------------------------------------------


def test_subscription_auto_close_on_max_drops() -> None:
    """Subscriber auto-closes after exceeding max_drops threshold."""
    sub = EventSubscription(sub_id="s1", maxsize=2, max_drops=3, source="test")
    events = [Event(f"e{i}", EventType.TRADE_INGESTED, "ts", "", {}) for i in range(10)]
    for e in events:
        sub.put(e)
    assert sub.closed
    stats = sub.get_stats()
    assert stats["events_dropped"] >= 3
    assert stats["max_drops"] == 3
    assert stats["closed_at"] is not None


def test_subscription_no_auto_close_when_max_drops_zero() -> None:
    """max_drops=0 disables auto-close (default)."""
    sub = EventSubscription(sub_id="s1", maxsize=2, max_drops=0, source="test")
    events = [Event(f"e{i}", EventType.TRADE_INGESTED, "ts", "", {}) for i in range(20)]
    for e in events:
        sub.put(e)
    assert not sub.closed
    assert sub.get_stats()["events_dropped"] > 0


def test_subscription_auto_close_stops_accepting_events() -> None:
    """After auto-close, put() is a no-op."""
    sub = EventSubscription(sub_id="s1", maxsize=2, max_drops=1, source="test")
    e1 = Event("e1", EventType.TRADE_INGESTED, "ts", "", {})
    e2 = Event("e2", EventType.TRADE_INGESTED, "ts", "", {})
    e3 = Event("e3", EventType.TRADE_INGESTED, "ts", "", {})
    e4 = Event("e4", EventType.TRADE_INGESTED, "ts", "", {})
    sub.put(e1)
    sub.put(e2)
    sub.put(e3)  # triggers overflow + auto-close (1 drop >= max_drops=1)
    assert sub.closed
    enqueued_before = sub.get_stats()["events_enqueued"]
    sub.put(e4)  # should be silently ignored
    assert sub.get_stats()["events_enqueued"] == enqueued_before


def test_bus_subscribe_passes_max_drops() -> None:
    """EventBus.subscribe() forwards max_drops to EventSubscription."""
    bus = EventBus()
    sub = bus.subscribe(max_drops=500, source="test")
    stats = sub.get_stats()
    assert stats["max_drops"] == 500
    bus.unsubscribe(sub)


# ---------------------------------------------------------------------------
# Batch drain
# ---------------------------------------------------------------------------


def test_drain_returns_batch() -> None:
    """drain() returns multiple events in a single call."""
    sub = EventSubscription(sub_id="s1", maxsize=100, source="test")
    for i in range(10):
        sub.put(Event(f"e{i}", EventType.TRADE_INGESTED, "ts", "", {"i": i}))
    batch = sub.drain(max_batch=64, timeout=0.1)
    assert batch is not None
    assert len(batch) == 10
    assert batch[0].event_id == "e0"
    assert batch[-1].event_id == "e9"
    stats = sub.get_stats()
    assert stats["events_consumed"] == 10


def test_drain_respects_max_batch() -> None:
    """drain() caps at max_batch even if more events are available."""
    sub = EventSubscription(sub_id="s1", maxsize=100, source="test")
    for i in range(20):
        sub.put(Event(f"e{i}", EventType.TRADE_INGESTED, "ts", "", {}))
    batch = sub.drain(max_batch=5, timeout=0.1)
    assert batch is not None
    assert len(batch) == 5
    # Remaining 15 still in queue
    assert sub.get_stats()["queue_size"] == 15


def test_drain_returns_none_on_timeout() -> None:
    """drain() returns None when queue is empty and timeout expires."""
    sub = EventSubscription(sub_id="s1", maxsize=100, source="test")
    result = sub.drain(max_batch=64, timeout=0.01)
    assert result is None


def test_drain_returns_none_on_closed() -> None:
    """drain() returns None when subscription is closed via sentinel."""
    sub = EventSubscription(sub_id="s1", maxsize=100, source="test")
    sub.close()
    result = sub.drain(max_batch=64, timeout=0.1)
    assert result is None
    assert sub.closed


def test_bus_reaps_auto_closed_subscriber() -> None:
    """publish() reaps subscribers that were auto-closed by max_drops."""
    bus = EventBus()
    sub = bus.subscribe(maxsize=2, max_drops=1, source="test")
    assert bus.subscriber_count == 1
    # Fill and overflow to trigger auto-close
    for i in range(5):
        bus.publish(EventType.TRADE_INGESTED, {"i": i})
    assert sub.closed
    # Next publish should reap the closed subscriber
    bus.publish(EventType.TRADE_INGESTED)
    assert bus.subscriber_count == 0

