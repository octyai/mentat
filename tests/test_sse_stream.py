"""Tests for SSE _event_stream async generator and create_stream_response."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import pytest

from mentat.api.event_bus import (
    Event,
    EventBus,
    EventType,
    EventSubscription,
    init_event_bus,
    reset_event_bus,
)
from mentat.api.sse import (
    KEEPALIVE_INTERVAL,
    _event_stream,
    _parse_filter_types,
    create_stream_response,
    sse_format,
)


# ---------------------------------------------------------------------------
# _event_stream: replay history via since_id
# ---------------------------------------------------------------------------


def test_event_stream_replays_history():
    """_event_stream yields SSE-formatted history events when since_id is given."""
    bus = EventBus()
    e1 = bus.publish(EventType.TRADE_INGESTED, {"i": 1})
    e2 = bus.publish(EventType.DRIFT_ALERT, {"i": 2})
    e3 = bus.publish(EventType.TRADE_INGESTED, {"i": 3})

    collected: list[str] = []

    async def _run():
        gen = _event_stream(bus, filter_types=None, since_id=e1.event_id)
        count = 0
        async for chunk in gen:
            collected.append(chunk)
            count += 1
            if count >= 2:
                break

    asyncio.run(asyncio.wait_for(_run(), timeout=5.0))
    assert len(collected) == 2
    # Should contain e2 and e3 (after e1)
    assert "drift.alert" in collected[0]
    assert '"i": 2' in collected[0] or '"i":2' in collected[0]
    assert '"i": 3' in collected[1] or '"i":3' in collected[1]


def test_event_stream_replays_with_filter():
    """_event_stream replay respects filter_types."""
    bus = EventBus()
    e1 = bus.publish(EventType.TRADE_INGESTED, {"i": 1})
    bus.publish(EventType.DRIFT_ALERT, {"i": 2})
    bus.publish(EventType.TRADE_INGESTED, {"i": 3})

    collected: list[str] = []

    async def _run():
        gen = _event_stream(
            bus,
            filter_types={EventType.TRADE_INGESTED},
            since_id=e1.event_id,
        )
        async for chunk in gen:
            collected.append(chunk)
            if len(collected) >= 1:
                break

    asyncio.run(asyncio.wait_for(_run(), timeout=5.0))
    # Only e3 (trade.ingested after e1), e2 (drift.alert) filtered out
    assert len(collected) == 1
    assert "trade.ingested" in collected[0]


# ---------------------------------------------------------------------------
# _event_stream: live events
# ---------------------------------------------------------------------------


def test_event_stream_yields_live_events():
    """_event_stream yields events published after subscription (may batch)."""
    bus = EventBus()
    collected: list[str] = []

    async def _run():
        async def _consume():
            async for chunk in _event_stream(bus, filter_types=None, since_id=None):
                collected.append(chunk)
                # Events may arrive as a single batch, so check content
                combined = "".join(collected)
                if "drift.alert" in combined and "trade.ingested" in combined:
                    break

        async def _publish():
            await asyncio.sleep(0.1)
            bus.publish(EventType.DRIFT_ALERT, {"x": 1})
            bus.publish(EventType.TRADE_INGESTED, {"x": 2})

        await asyncio.gather(
            asyncio.wait_for(_consume(), timeout=5.0),
            _publish(),
        )

    asyncio.run(_run())
    combined = "".join(collected)
    assert "drift.alert" in combined
    assert "trade.ingested" in combined


def test_event_stream_keepalive_on_timeout():
    """_event_stream yields keepalive comment when no events arrive."""
    bus = EventBus()
    collected: list[str] = []

    async def _run():
        with patch("mentat.api.sse.KEEPALIVE_INTERVAL", 0.1), \
             patch("mentat.api.sse.POLL_INTERVAL", 0.05):
            async for chunk in _event_stream(bus, filter_types=None, since_id=None):
                collected.append(chunk)
                if len(collected) >= 1:
                    break

    asyncio.run(asyncio.wait_for(_run(), timeout=5.0))
    assert len(collected) == 1
    assert collected[0] == ":keepalive\n\n"


def test_event_stream_stops_on_closed_subscription():
    """_event_stream stops when subscription is closed."""
    bus = EventBus()
    collected: list[str] = []

    async def _run():
        async def _consume():
            async for chunk in _event_stream(bus, filter_types=None, since_id=None):
                collected.append(chunk)

        async def _close():
            await asyncio.sleep(0.1)
            with bus._lock:
                for sub in bus._subscribers.values():
                    sub.close()

        with patch("mentat.api.sse.KEEPALIVE_INTERVAL", 0.05), \
             patch("mentat.api.sse.POLL_INTERVAL", 0.02):
            await asyncio.gather(_consume(), _close())

    asyncio.run(asyncio.wait_for(_run(), timeout=5.0))


# ---------------------------------------------------------------------------
# _event_stream: prometheus counter integration
# ---------------------------------------------------------------------------


def test_event_stream_increments_sse_counter():
    """_event_stream increments/decrements ACTIVE_SSE_CONNECTIONS gauge."""
    bus = EventBus()
    inc_calls = []
    dec_calls = []

    class FakeGauge:
        def inc(self):
            inc_calls.append(1)
        def dec(self):
            dec_calls.append(1)

    async def _run():
        import mentat.api.prometheus as prom_mod
        original = getattr(prom_mod, "ACTIVE_SSE_CONNECTIONS", None)
        prom_mod.ACTIVE_SSE_CONNECTIONS = FakeGauge()
        try:
            with patch("mentat.api.sse.KEEPALIVE_INTERVAL", 0.05), \
                 patch("mentat.api.sse.POLL_INTERVAL", 0.02):
                gen = _event_stream(bus, None, None)
                try:
                    async for chunk in gen:
                        break  # Exit after first keepalive
                finally:
                    # Explicitly close to trigger the finally block in the generator
                    await gen.aclose()
        finally:
            if original is not None:
                prom_mod.ACTIVE_SSE_CONNECTIONS = original

    asyncio.run(asyncio.wait_for(_run(), timeout=5.0))
    assert len(inc_calls) == 1
    assert len(dec_calls) == 1


def test_event_stream_registers_sse_subscriber_metadata():
    """_event_stream registers SSE subscribers with source and metadata."""
    bus = EventBus()
    seen_stats = []

    async def _run():
        with patch("mentat.api.sse.KEEPALIVE_INTERVAL", 0.05), \
             patch("mentat.api.sse.POLL_INTERVAL", 0.02):
            gen = _event_stream(
                bus,
                None,
                None,
                subscriber_metadata={"client_host": "127.0.0.1", "types": "drift.alert"},
            )
            try:
                async for _chunk in gen:
                    seen_stats.extend(bus.get_subscriber_stats())
                    break
            finally:
                await gen.aclose()

    asyncio.run(asyncio.wait_for(_run(), timeout=5.0))
    assert len(seen_stats) == 1
    assert seen_stats[0]["source"] == "sse"
    assert seen_stats[0]["metadata"]["client_host"] == "127.0.0.1"


# ---------------------------------------------------------------------------
# create_stream_response
# ---------------------------------------------------------------------------


def test_create_stream_response_returns_streaming_response():
    """create_stream_response returns a StreamingResponse with correct headers."""
    reset_event_bus()
    init_event_bus()
    try:
        resp = create_stream_response(types=None, since_id=None)
        assert resp.media_type == "text/event-stream"
        assert resp.headers.get("Cache-Control") == "no-cache"
        assert resp.headers.get("X-Accel-Buffering") == "no"
    finally:
        reset_event_bus()


def test_create_stream_response_with_filter():
    """create_stream_response parses type filter."""
    reset_event_bus()
    init_event_bus()
    try:
        resp = create_stream_response(types="drift.alert", since_id=None)
        assert resp.media_type == "text/event-stream"
    finally:
        reset_event_bus()


def test_create_stream_response_raises_without_bus():
    """create_stream_response raises RuntimeError when bus not initialized."""
    reset_event_bus()
    with pytest.raises(RuntimeError, match="Event bus not initialized"):
        create_stream_response()


# ---------------------------------------------------------------------------
# _parse_filter_types: edge cases
# ---------------------------------------------------------------------------


def test_parse_filter_types_all_invalid_returns_none():
    """If all types are invalid, returns None (not empty set)."""
    result = _parse_filter_types("bogus,also_bogus")
    assert result is None


def test_parse_filter_types_empty_segments():
    """Empty segments (e.g. trailing comma) are ignored."""
    result = _parse_filter_types("drift.alert,,")
    assert result is not None
    assert len(result) == 1
