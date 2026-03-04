"""FastAPI lifespan: startup/shutdown for databases and stores."""

from __future__ import annotations

import logging
import signal
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from fastapi import FastAPI

logger = logging.getLogger(__name__)

# Registry of resources to close on shutdown
_shutdown_callbacks: list[Any] = []


def register_shutdown(callback: Any) -> None:
    """Register a callable to be invoked on shutdown (close/flush)."""
    _shutdown_callbacks.append(callback)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI lifespan: startup init, graceful shutdown."""
    logger.info("mentat api startup")

    # Setup signal handlers for graceful shutdown
    original_sigterm = signal.getsignal(signal.SIGTERM)
    original_sigint = signal.getsignal(signal.SIGINT)

    shutdown_requested = False

    def _signal_handler(signum: int, frame: Any) -> None:
        nonlocal shutdown_requested
        if not shutdown_requested:
            shutdown_requested = True
            logger.info("shutdown signal received: %s", signal.Signals(signum).name)

    try:
        signal.signal(signal.SIGTERM, _signal_handler)
    except (OSError, ValueError):
        pass  # Not main thread or unsupported

    yield  # App runs here

    # Shutdown: close all registered resources
    logger.info("mentat api shutdown: closing %d resources", len(_shutdown_callbacks))
    for cb in reversed(_shutdown_callbacks):
        try:
            if callable(cb):
                cb()
            elif hasattr(cb, "close"):
                cb.close()
            elif hasattr(cb, "flush"):
                cb.flush()
        except Exception as e:
            logger.warning("shutdown callback error: %s", e)
    _shutdown_callbacks.clear()

    # Restore original signal handlers
    try:
        signal.signal(signal.SIGTERM, original_sigterm)
        signal.signal(signal.SIGINT, original_sigint)
    except (OSError, ValueError):
        pass

    logger.info("mentat api shutdown complete")
