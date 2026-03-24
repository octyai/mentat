"""FastAPI lifespan: startup/shutdown for databases and stores."""

from __future__ import annotations

import logging
import os
import signal
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from fastapi import FastAPI

from mentat.db.factory import get_backend

logger = logging.getLogger(__name__)

# Registry of resources to close on shutdown
_shutdown_callbacks: list[Any] = []


def register_shutdown(callback: Any) -> None:
    """Register a callable to be invoked on shutdown (close/flush)."""
    _shutdown_callbacks.append(callback)


def _wait_for_database(max_retries: int = 10, base_delay: float = 1.0) -> bool:
    """Wait for PostgreSQL to become reachable with exponential backoff.

    Returns True if the database is reachable, False if all retries exhausted.
    """
    import time as _time

    url = os.environ.get("DATABASE_URL", "")
    if not url:
        logger.warning("DATABASE_URL not set — skipping DB readiness check")
        return False

    for attempt in range(1, max_retries + 1):
        try:
            backend = get_backend()
            backend.fetch_one("SELECT 1 AS ok")
            logger.info("database ready (attempt %d/%d)", attempt, max_retries)
            return True
        except Exception as exc:
            delay = min(base_delay * (2 ** (attempt - 1)), 30.0)
            logger.warning(
                "database not ready (attempt %d/%d): %s — retrying in %.1fs",
                attempt, max_retries, exc, delay,
            )
            if attempt < max_retries:
                _time.sleep(delay)

    logger.error(
        "database not reachable after %d attempts — starting in degraded mode",
        max_retries,
    )
    return False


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

    # Wait for PostgreSQL with exponential backoff before initializing stores.
    # This prevents crashes when Mentat starts before TimescaleDB is ready.
    db_ready = _wait_for_database()

    # Run pending migrations
    if db_ready:
        try:
            from mentat.migrations.runner import get_all_runners
            backend = get_backend()
            runners = get_all_runners()
            for name, runner in runners.items():
                results = runner.run(backend)
                for r in results:
                    logger.info("migration %s: %s", name, r)
        except Exception as e:
            logger.error("migration runner failed: %s", e)

    # Initialize in-process event bus (required for SSE and all subsystem publishers)
    from mentat.api.event_bus import init_event_bus, reset_event_bus
    init_event_bus()
    _shutdown_callbacks.append(reset_event_bus)

    # Initialize Dragonfly bridge for event bus dual-write (optional)
    try:
        from mentat.api.dragonfly import init_dragonfly_bridge, reset_dragonfly_bridge
        init_dragonfly_bridge()
        _shutdown_callbacks.append(reset_dragonfly_bridge)
    except ImportError:
        pass  # redis not installed — bridge disabled

    # Initialize Dragonfly subscriber for Crank → Mentat events (optional)
    try:
        from mentat.api.dragonfly_subscriber import (
            init_dragonfly_subscriber,
            reset_dragonfly_subscriber,
        )
        subscriber = init_dragonfly_subscriber()
        if subscriber is not None:
            subscriber.bootstrap_snapshots()
            subscriber.start()
            _shutdown_callbacks.append(reset_dragonfly_subscriber)
    except ImportError:
        pass  # redis not installed — subscriber disabled

    # Auto-start scheduler (with discovery job) if enabled
    if os.environ.get("MENTAT_AUTO_SCHEDULER", "1") == "1":
        try:
            from mentat.api.singletons import _get_scheduler
            sched = _get_scheduler()
            if not sched.is_running:
                sched.start()
                logger.info("scheduler auto-started")
        except Exception as e:
            logger.warning("scheduler auto-start failed: %s", e)

    # Auto-start rebalancing reactor if enabled
    if os.environ.get("MENTAT_AUTO_REACTOR", "1") == "1":
        try:
            from mentat.api.singletons import _get_rebalancing_reactor
            reactor = _get_rebalancing_reactor()
            reactor.start()
            _shutdown_callbacks.append(reactor.stop)
            logger.info("rebalancing reactor auto-started")
        except Exception as e:
            logger.warning("rebalancing reactor auto-start failed: %s", e)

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
