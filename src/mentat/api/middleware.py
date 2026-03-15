"""Request correlation middleware for structured logging."""

from __future__ import annotations

import contextvars
import logging
from typing import Any
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)

# Context variables for correlation IDs
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")
job_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("job_id", default="")
model_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("model_id", default="")


def get_correlation_context() -> dict[str, str]:
    """Get current correlation IDs as a dict (for log records)."""
    ctx: dict[str, str] = {}
    rid = request_id_var.get("")
    if rid:
        ctx["request_id"] = rid
    jid = job_id_var.get("")
    if jid:
        ctx["job_id"] = jid
    mid = model_id_var.get("")
    if mid:
        ctx["model_id"] = mid
    return ctx


def bind_job_context(*, job_id: str = "", model_id: str = "") -> None:
    """Bind job/model context for structured logging within a task."""
    if job_id:
        job_id_var.set(job_id)
    if model_id:
        model_id_var.set(model_id)


def clear_job_context() -> None:
    """Clear job/model context vars."""
    job_id_var.set("")
    model_id_var.set("")


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Assign a unique request_id to each request and bind it to context.

    Also extracts job_id and model_id from path parameters or query params.
    Sets X-Request-Id response header.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        # Generate or extract request ID
        rid = request.headers.get("X-Request-Id", "").strip() or str(uuid4())
        request_id_var.set(rid)

        # Extract job_id / model_id from path if present
        path = request.url.path
        path_parts = path.strip("/").split("/")

        # Try to extract model_id from paths like /api/models/{model_id}/...
        # or /api/ml/models/{model_id}/...
        jid = ""
        mid = ""
        for i, part in enumerate(path_parts):
            if part == "models" and i + 1 < len(path_parts) and path_parts[i + 1] not in (
                "compare",
                "upload",
            ):
                mid = path_parts[i + 1]
            if part == "jobs" and i + 1 < len(path_parts):
                jid = path_parts[i + 1]

        # Also check query params
        if not mid:
            mid = request.query_params.get("model_id", "")

        job_id_var.set(jid)
        model_id_var.set(mid)

        try:
            response = await call_next(request)
            response.headers["X-Request-Id"] = rid
            return response
        finally:
            # Clean up context
            request_id_var.set("")
            job_id_var.set("")
            model_id_var.set("")
