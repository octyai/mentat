"""SSE streaming endpoint for the event bus."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, AsyncIterator

from starlette.requests import Request
from starlette.responses import StreamingResponse

from mentat.api.event_bus import Event, EventBus, EventType, get_event_bus

logger = logging.getLogger(__name__)

KEEPALIVE_INTERVAL = 30  # seconds between keepalive comments
POLL_INTERVAL = 5  # seconds between disconnect checks
SSE_MAX_DROPS = 10_000  # auto-close SSE subscriber after this many drops
SSE_DRAIN_BATCH = 64  # max events per batch yield


def sse_format(event: Event) -> str:
    """Format an Event as an SSE text block."""
    lines = [
        f"id:{event.event_id}",
        f"event:{event.event_type.value}",
        f"data:{json.dumps(event.to_dict(), default=str)}",
    ]
    return "\n".join(lines) + "\n\n"


def _parse_filter_types(types_param: str | None) -> set[EventType] | None:
    """Parse comma-separated event type values into a set of EventType enums."""
    if not types_param:
        return None
    result: set[EventType] = set()
    for raw in types_param.split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            result.add(EventType(raw))
        except ValueError:
            logger.warning("unknown event type filter: %s", raw)
    return result or None


async def _event_stream(
    bus: EventBus,
    filter_types: set[EventType] | None,
    since_id: str | None,
    subscriber_metadata: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AsyncIterator[str]:
    """Async generator that yields SSE-formatted events."""
    # Replay history first
    if since_id:
        for event in bus.get_history(event_types=filter_types, since_id=since_id, limit=1000):
            yield sse_format(event)

    sub = bus.subscribe(
        filter_types=filter_types,
        source="sse",
        metadata=subscriber_metadata,
        max_drops=SSE_MAX_DROPS,
    )
    try:
        from mentat.api.prometheus import ACTIVE_SSE_CONNECTIONS
        ACTIVE_SSE_CONNECTIONS.inc()
    except Exception:
        pass
    try:
        last_activity = time.monotonic()
        while True:
            # Detect client disconnect early
            if request is not None and await request.is_disconnected():
                break
            # Batch drain: pull up to SSE_DRAIN_BATCH events in one to_thread call
            batch = await asyncio.to_thread(
                sub.drain, max_batch=SSE_DRAIN_BATCH, timeout=POLL_INTERVAL,
            )
            if batch is None:
                if sub.closed:
                    break
                # Send keepalive if enough idle time has passed
                if time.monotonic() - last_activity >= KEEPALIVE_INTERVAL:
                    yield ":keepalive\n\n"
                    last_activity = time.monotonic()
            else:
                yield "".join(sse_format(e) for e in batch)
                last_activity = time.monotonic()
    finally:
        try:
            from mentat.api.prometheus import ACTIVE_SSE_CONNECTIONS
            ACTIVE_SSE_CONNECTIONS.dec()
        except Exception:
            pass
        bus.unsubscribe(sub)


def create_stream_response(
    types: str | None = None,
    since_id: str | None = None,
    subscriber_metadata: dict[str, Any] | None = None,
    request: Request | None = None,
) -> StreamingResponse:
    """Create an SSE StreamingResponse for the event stream."""
    bus = get_event_bus()
    if bus is None:
        raise RuntimeError("Event bus not initialized")
    filter_types = _parse_filter_types(types)
    return StreamingResponse(
        _event_stream(bus, filter_types, since_id, subscriber_metadata, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
