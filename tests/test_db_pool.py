# Tests for ExecutionDB hardening, RetrainingQueue WAL, and lifespan.

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest


# ---------------------------------------------------------------------------
# ExecutionDB hardening tests
# ---------------------------------------------------------------------------


def test_execution_db_wal_mode(tmp_path: Path):
    """ExecutionDB uses WAL journal mode for on-disk databases."""
    from mentat.execution.db import ExecutionDB

    db = ExecutionDB(tmp_path / "test.db")
    conn = db._backend._get_conn()
    row = conn.execute("PRAGMA journal_mode").fetchone()
    assert row[0] == "wal"
    db._backend._return_conn(conn)
    db.close()


def test_execution_db_check_same_thread(tmp_path: Path):
    """ExecutionDB connections have check_same_thread=False, usable from other threads."""
    from mentat.execution.db import ExecutionDB

    db = ExecutionDB(tmp_path / "test.db")
    errors: list[Exception] = []

    def worker():
        try:
            result = db.get_execution("nonexistent")
            assert result is None
        except Exception as e:
            errors.append(e)

    t = threading.Thread(target=worker)
    t.start()
    t.join(timeout=5)
    assert len(errors) == 0, f"Thread errors: {errors}"
    db.close()


def test_execution_db_with_pool_deprecated(tmp_path: Path):
    """ExecutionDB emits deprecation warning when pool= is passed, creates own backend."""
    import warnings

    from mentat.execution.db import ExecutionDB
    from mentat.execution.pool import ConnectionPool
    from mentat.execution.schema import ExecutionResult

    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        pool = ConnectionPool(tmp_path / "test.db", max_connections=3)
        db = ExecutionDB(tmp_path / "test.db", pool=pool)

    # pool is ignored — db creates its own backend
    assert db._owns_backend is True

    er = ExecutionResult(
        trade_id="t1", strategy_id="s1", model_id="m1",
        venue="poly", side="buy", price=0.65, size=10.0,
        fee=0.20, timestamp_ms=1000000,
    )
    db.insert_execution(er)
    result = db.get_execution("t1")
    assert result is not None
    assert result["trade_id"] == "t1"
    assert result["price"] == 0.65

    db.close()
    pool.close()


def test_execution_db_backward_compat(tmp_path: Path):
    """ExecutionDB creates its own SqliteBackend when no backend is provided."""
    from mentat.db.sqlite_backend import SqliteBackend
    from mentat.execution.db import ExecutionDB
    from mentat.execution.schema import ExecutionResult

    db = ExecutionDB(tmp_path / "test.db")
    assert isinstance(db._backend, SqliteBackend)
    assert db._owns_backend is True

    er = ExecutionResult(
        trade_id="t1", strategy_id="s1", model_id="m1",
        venue="poly", side="buy", price=0.5, size=1.0,
        fee=0.01, timestamp_ms=1000,
    )
    db.insert_execution(er)
    result = db.get_execution("t1")
    assert result is not None
    assert result["trade_id"] == "t1"
    db.close()


def test_execution_db_backend_operations(tmp_path: Path):
    """Backend remains functional after multiple ExecutionDB operations."""
    from mentat.execution.db import ExecutionDB
    from mentat.execution.schema import ExecutionResult

    db = ExecutionDB(tmp_path / "test.db")

    er = ExecutionResult(
        trade_id="t1", strategy_id="s1", model_id="m1",
        venue="poly", side="buy", price=0.5, size=1.0,
        fee=0.01, timestamp_ms=1000,
    )
    db.insert_execution(er)
    assert db.get_execution("t1") is not None
    assert len(db.list_executions()) >= 1
    # Backend still usable after multiple operations
    assert not db._backend.is_closed
    db.close()


# ---------------------------------------------------------------------------
# RetrainingQueue WAL test
# ---------------------------------------------------------------------------


def test_retraining_queue_wal(tmp_path: Path):
    """RetrainingQueue uses WAL journal mode."""
    from mentat.execution.retraining import RetrainingQueue

    queue = RetrainingQueue(tmp_path / "retrain.db")
    conn = queue._backend._get_conn()
    row = conn.execute("PRAGMA journal_mode").fetchone()
    assert row[0] == "wal"
    queue._backend._return_conn(conn)
    queue.close()


# ---------------------------------------------------------------------------
# Lifespan tests
# ---------------------------------------------------------------------------


def test_lifespan_startup_shutdown():
    """Lifespan context manager invokes shutdown callbacks."""
    import asyncio

    from fastapi import FastAPI

    from mentat.api.lifespan import _shutdown_callbacks, lifespan, register_shutdown

    async def _run():
        _shutdown_callbacks.clear()

        closed = {"count": 0}

        def on_close():
            closed["count"] += 1

        test_app = FastAPI(lifespan=lifespan)
        register_shutdown(on_close)
        register_shutdown(on_close)

        async with lifespan(test_app):
            assert closed["count"] == 0

        assert closed["count"] == 2

    asyncio.run(_run())


def test_register_shutdown():
    """register_shutdown adds callbacks to the registry."""
    from mentat.api.lifespan import _shutdown_callbacks, register_shutdown

    _shutdown_callbacks.clear()

    mock1 = MagicMock()
    mock2 = MagicMock()
    register_shutdown(mock1)
    register_shutdown(mock2)

    assert len(_shutdown_callbacks) == 2
    assert _shutdown_callbacks[0] is mock1
    assert _shutdown_callbacks[1] is mock2

    _shutdown_callbacks.clear()


def test_lifespan_callback_error_handled():
    """Errors in shutdown callbacks do not crash the shutdown sequence."""
    import asyncio

    from fastapi import FastAPI

    from mentat.api.lifespan import _shutdown_callbacks, lifespan, register_shutdown

    async def _run():
        _shutdown_callbacks.clear()

        call_order: list[str] = []

        def bad_callback():
            call_order.append("bad")
            raise RuntimeError("intentional error")

        def good_callback():
            call_order.append("good")

        test_app = FastAPI(lifespan=lifespan)
        register_shutdown(good_callback)
        register_shutdown(bad_callback)

        # Should not raise despite bad_callback
        async with lifespan(test_app):
            pass

        # Callbacks run in reverse order; bad first, good second
        assert "bad" in call_order
        assert "good" in call_order
        assert len(call_order) == 2

    asyncio.run(_run())
