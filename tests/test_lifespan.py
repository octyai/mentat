"""Tests for API lifespan: startup/shutdown hooks (M-PRD-066)."""

from __future__ import annotations

import asyncio
import signal
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI

from mentat.api.lifespan import (
    _shutdown_callbacks,
    lifespan,
    register_shutdown,
)


@pytest.fixture(autouse=True)
def _clean_callbacks():
    """Ensure shutdown callback list is clean before/after each test."""
    _shutdown_callbacks.clear()
    yield
    _shutdown_callbacks.clear()


def _run_lifespan(app, body=None):
    """Run lifespan with Dragonfly imports suppressed to avoid side effects."""
    async def _run():
        # Suppress Dragonfly imports so they don't add callbacks
        with patch("mentat.api.lifespan.signal.signal"):
            with patch.dict("sys.modules", {
                "mentat.api.dragonfly": None,
                "mentat.api.dragonfly_subscriber": None,
            }):
                async with lifespan(app):
                    if body:
                        body()

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# register_shutdown
# ---------------------------------------------------------------------------


def test_register_shutdown_adds_callback():
    """register_shutdown appends to the global callback list."""
    cb = MagicMock()
    register_shutdown(cb)
    assert cb in _shutdown_callbacks


def test_register_shutdown_multiple():
    """Multiple callbacks can be registered."""
    cb1, cb2 = MagicMock(), MagicMock()
    register_shutdown(cb1)
    register_shutdown(cb2)
    assert len(_shutdown_callbacks) == 2


# ---------------------------------------------------------------------------
# lifespan: basic startup/shutdown
# ---------------------------------------------------------------------------


def test_lifespan_startup_shutdown():
    """lifespan context manager calls shutdown callbacks in reverse order."""
    call_order: list[str] = []
    register_shutdown(lambda: call_order.append("first"))
    register_shutdown(lambda: call_order.append("second"))

    _run_lifespan(FastAPI(), body=lambda: None)

    assert call_order == ["second", "first"]
    assert len(_shutdown_callbacks) == 0


def test_lifespan_shutdown_callback_error_handled():
    """lifespan handles errors in shutdown callbacks gracefully."""
    good_called = []

    def bad_callback():
        raise RuntimeError("oops")

    def good_callback():
        good_called.append(True)

    register_shutdown(good_callback)
    register_shutdown(bad_callback)

    _run_lifespan(FastAPI())

    # bad_callback runs first (reversed), good_callback still runs
    assert len(good_called) == 1


def test_lifespan_close_attribute_callback():
    """lifespan calls .close() on non-callable objects with close attribute."""

    class Closeable:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True

    obj = Closeable()
    # Make it not callable (lifespan checks callable() first)
    register_shutdown(obj)

    _run_lifespan(FastAPI())
    assert obj.closed is True


def test_lifespan_flush_attribute_callback():
    """lifespan calls .flush() on objects that only have flush."""

    class Flushable:
        def __init__(self):
            self.flushed = False
        def flush(self):
            self.flushed = True

    obj = Flushable()
    register_shutdown(obj)

    _run_lifespan(FastAPI())
    assert obj.flushed is True


# ---------------------------------------------------------------------------
# lifespan: signal handling
# ---------------------------------------------------------------------------


def test_lifespan_sets_signal_handlers():
    """lifespan installs SIGTERM handler during startup."""
    signal_calls = {}

    def mock_signal(signum, handler):
        signal_calls[signum] = handler
        return signal.SIG_DFL

    app = FastAPI()

    async def _run():
        with patch("mentat.api.lifespan.signal.signal", side_effect=mock_signal):
            with patch.dict("sys.modules", {
                "mentat.api.dragonfly": None,
                "mentat.api.dragonfly_subscriber": None,
            }):
                async with lifespan(app):
                    assert signal.SIGTERM in signal_calls

    asyncio.run(_run())


def test_lifespan_signal_handler_oserror():
    """lifespan handles OSError from signal.signal gracefully."""
    app = FastAPI()

    async def _run():
        with patch("mentat.api.lifespan.signal.signal", side_effect=OSError):
            with patch.dict("sys.modules", {
                "mentat.api.dragonfly": None,
                "mentat.api.dragonfly_subscriber": None,
            }):
                async with lifespan(app):
                    pass

    asyncio.run(_run())  # Should not raise


def test_lifespan_signal_handler_value_error():
    """lifespan handles ValueError from signal.signal (not main thread)."""
    app = FastAPI()

    async def _run():
        with patch("mentat.api.lifespan.signal.signal", side_effect=ValueError):
            with patch.dict("sys.modules", {
                "mentat.api.dragonfly": None,
                "mentat.api.dragonfly_subscriber": None,
            }):
                async with lifespan(app):
                    pass

    asyncio.run(_run())  # Should not raise


# ---------------------------------------------------------------------------
# lifespan: callbacks cleared even on empty list
# ---------------------------------------------------------------------------


def test_lifespan_empty_callbacks():
    """lifespan works with no registered callbacks."""
    _run_lifespan(FastAPI())
    assert len(_shutdown_callbacks) == 0
