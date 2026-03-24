"""Tests for SSE streaming endpoint (M-PRD-057)."""

from __future__ import annotations

import json
import threading
import time

from fastapi.testclient import TestClient

from mentat.api.event_bus import (
    Event,
    EventBus,
    EventType,
    init_event_bus,
    reset_event_bus,
)
from mentat.api.sse import _parse_filter_types, sse_format


# ---------------------------------------------------------------------------
# sse_format
# ---------------------------------------------------------------------------


def test_sse_format_structure() -> None:
    e = Event(
        event_id="e1",
        event_type=EventType.DRIFT_ALERT,
        timestamp="2026-01-01T00:00:00+00:00",
        correlation_id="req-1",
        payload={"model_id": "m1"},
    )
    text = sse_format(e)
    assert text.startswith("id:e1\n")
    assert "event:drift.alert\n" in text
    assert "data:" in text
    assert text.endswith("\n\n")
    # data line should be valid JSON
    data_line = [l for l in text.strip().split("\n") if l.startswith("data:")][0]
    parsed = json.loads(data_line[5:])
    assert parsed["event_type"] == "drift.alert"


def test_sse_format_all_event_types() -> None:
    for et in EventType:
        e = Event("eid", et, "ts", "", {})
        text = sse_format(e)
        assert f"event:{et.value}\n" in text


# ---------------------------------------------------------------------------
# _parse_filter_types
# ---------------------------------------------------------------------------


def test_parse_filter_types_none() -> None:
    assert _parse_filter_types(None) is None
    assert _parse_filter_types("") is None


def test_parse_filter_types_valid() -> None:
    result = _parse_filter_types("drift.alert,retrain.requested")
    assert result is not None
    assert EventType.DRIFT_ALERT in result
    assert EventType.RETRAIN_REQUESTED in result
    assert len(result) == 2


def test_parse_filter_types_ignores_unknown() -> None:
    result = _parse_filter_types("drift.alert,bogus.type")
    assert result is not None
    assert len(result) == 1


def test_parse_filter_types_trims_whitespace() -> None:
    result = _parse_filter_types(" drift.alert , retrain.requested ")
    assert result is not None
    assert len(result) == 2


# ---------------------------------------------------------------------------
# SSE endpoint via TestClient (non-streaming)
# ---------------------------------------------------------------------------


def _get_app():
    """Get the FastAPI app and ensure event bus is initialized."""
    reset_event_bus()
    bus = init_event_bus()
    from mentat.api.app import app
    return app, bus


def test_events_types_endpoint() -> None:
    app, bus = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/events/types")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["event_types"]) == 39
    assert "drift.alert" in data["event_types"]
    reset_event_bus()


def test_events_history_endpoint() -> None:
    app, bus = _get_app()
    bus.publish(EventType.TRADE_INGESTED, {"trade_id": "t1"})
    bus.publish(EventType.DRIFT_ALERT, {"model_id": "m1"})
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/events/history")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["events"]) == 2
    reset_event_bus()


def test_events_history_filtered() -> None:
    app, bus = _get_app()
    bus.publish(EventType.TRADE_INGESTED)
    bus.publish(EventType.DRIFT_ALERT)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/events/history?types=drift.alert")
    data = resp.json()
    assert len(data["events"]) == 1
    assert data["events"][0]["event_type"] == "drift.alert"
    reset_event_bus()


def test_events_history_limit() -> None:
    app, bus = _get_app()
    for i in range(10):
        bus.publish(EventType.TRADE_INGESTED, {"i": i})
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/events/history?limit=3")
    data = resp.json()
    assert len(data["events"]) == 3
    reset_event_bus()


def test_events_history_empty() -> None:
    app, bus = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/events/history")
    assert resp.status_code == 200
    assert resp.json()["events"] == []
    reset_event_bus()


def test_events_subscribers_endpoint() -> None:
    app, bus = _get_app()
    sub = bus.subscribe(source="test_suite", metadata={"client_host": "127.0.0.1"})
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/events/subscribers")
    assert resp.status_code == 200
    data = resp.json()
    assert data["subscriber_count"] == 1
    assert data["subscribers"][0]["source"] == "test_suite"
    assert data["subscribers"][0]["metadata"]["client_host"] == "127.0.0.1"
    bus.unsubscribe(sub)
    reset_event_bus()


# ---------------------------------------------------------------------------
# SSE stream — unit test approach (test the generator directly)
# ---------------------------------------------------------------------------


def test_stream_subscribe_and_receive() -> None:
    """Test the streaming mechanism at the bus level (no HTTP)."""
    bus = EventBus()
    sub = bus.subscribe(filter_types={EventType.DRIFT_ALERT})
    bus.publish(EventType.TRADE_INGESTED)  # filtered out
    bus.publish(EventType.DRIFT_ALERT, {"x": 1})

    e = sub.get(timeout=1)
    assert e is not None
    text = sse_format(e)
    assert "event:drift.alert" in text
    assert '"x": 1' in text or '"x":1' in text

    # No more events
    e2 = sub.get(timeout=0.1)
    assert e2 is None
    bus.unsubscribe(sub)


def test_stream_replay_via_history() -> None:
    """Test since_id replay at the bus level."""
    bus = EventBus()
    e1 = bus.publish(EventType.TRADE_INGESTED, {"i": 1})
    bus.publish(EventType.TRADE_INGESTED, {"i": 2})
    bus.publish(EventType.TRADE_INGESTED, {"i": 3})

    replayed = bus.get_history(since_id=e1.event_id)
    assert len(replayed) == 2
    texts = [sse_format(e) for e in replayed]
    combined = "".join(texts)
    assert '"i": 2' in combined or '"i":2' in combined
    assert '"i": 3' in combined or '"i":3' in combined


def test_stream_keepalive_on_timeout() -> None:
    """Subscription get() returns None on timeout, which triggers keepalive."""
    bus = EventBus()
    sub = bus.subscribe()
    result = sub.get(timeout=0.1)
    assert result is None  # triggers ":keepalive\n\n" in the SSE generator
    bus.unsubscribe(sub)


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def test_discovery_links_include_events() -> None:
    app, _ = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api")
    data = resp.json()
    assert "events_stream" in data["links"]
    assert "events_history" in data["links"]
    assert "events_types" in data["links"]
    reset_event_bus()
