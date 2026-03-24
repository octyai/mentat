from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from starlette.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["events"])


@router.get("/api/events/stream")
async def events_stream(
    request: Request,
    types: str | None = Query(None, description="Comma-separated event types to filter"),
    since_id: str | None = Query(None, description="Replay events after this event ID"),
) -> StreamingResponse:
    """SSE stream of real-time events from the event bus."""
    from mentat.api.event_bus import get_event_bus
    if get_event_bus() is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    from mentat.api.sse import create_stream_response
    subscriber_metadata = {
        "client_host": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent", ""),
        "types": types,
        "since_id": since_id,
        "path": request.url.path,
    }
    return create_stream_response(
        types=types,
        since_id=since_id,
        subscriber_metadata=subscriber_metadata,
        request=request,
    )


@router.get("/api/events/history")
def events_history(
    types: str | None = Query(None, description="Comma-separated event types to filter"),
    limit: int = Query(50, ge=1, le=1000, description="Max events to return"),
) -> dict[str, Any]:
    """JSON array of recent events from the ring buffer."""
    from mentat.api.event_bus import get_event_bus
    from mentat.api.sse import _parse_filter_types
    bus = get_event_bus()
    if bus is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    filter_types = _parse_filter_types(types)
    events = bus.get_history(event_types=filter_types, limit=limit)
    return {"events": [e.to_dict() for e in events]}


@router.get("/api/events/subscribers")
def events_subscribers() -> dict[str, Any]:
    """Debug snapshot of current event bus subscribers and queue health."""
    from mentat.api.event_bus import get_event_bus

    bus = get_event_bus()
    if bus is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    subscribers = bus.get_subscriber_stats()
    return {
        "subscriber_count": len(subscribers),
        "subscribers": subscribers,
    }


@router.get("/api/events/types")
def events_types() -> dict[str, Any]:
    """List all available EventType values."""
    from mentat.api.event_bus import EventType
    return {"event_types": [et.value for et in EventType]}
