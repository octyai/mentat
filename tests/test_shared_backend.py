"""Tests for shared backend wiring in singletons.py (PG-only architecture).

Verifies _get_shared_backend() and _ensure_shared_backend_shutdown() behave
correctly. All singletons require a DatabaseBackend — there is no SQLite mode.
"""

from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

from mentat.db.config import reset_config
from mentat.db.factory import reset_backend


def _singletons_mod():
    """Get the mentat.api.singletons module where factories live."""
    import mentat.api.singletons  # noqa: F401
    return sys.modules["mentat.api.singletons"]


def _app_mod():
    """Get the mentat.api.app module (not the FastAPI app object)."""
    import mentat.api.app  # noqa: F401 — ensure loaded
    return sys.modules["mentat.api.app"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_mock_backend() -> MagicMock:
    """Create a mock DatabaseBackend that satisfies all singleton constructors."""
    mock = MagicMock()
    mock.dialect = "postgresql"
    mock.is_closed = False
    mock.execute_script = MagicMock()
    mock.fetch_all = MagicMock(return_value=[])
    mock.fetch_one = MagicMock(return_value=None)
    mock.execute = MagicMock(return_value=0)
    return mock


def _reset_app_state():
    """Reset all singleton state that singletons.py caches."""
    smod = _singletons_mod()
    smod._shared_backend_shutdown_registered = False
    for fn_name in (
        "_get_monitor_db",
        "_get_reputation_db",
        "_get_execution_db",
        "_get_retraining_queue",
        "_get_rebalancing_reactor",
        "_get_portfolio_tracker",
        "_get_feature_store_db",
    ):
        fn = getattr(smod, fn_name, None)
        if fn and hasattr(fn, "_instance"):
            inst = fn._instance
            if hasattr(inst, "close"):
                try:
                    inst.close()
                except Exception:
                    pass
            del fn._instance


# ---------------------------------------------------------------------------
# _get_shared_backend
# ---------------------------------------------------------------------------


class TestGetSharedBackend:
    def setup_method(self):
        reset_config()
        reset_backend()

    def teardown_method(self):
        reset_config()
        reset_backend()

    def test_raises_without_database_url(self):
        """_get_shared_backend() raises when DATABASE_URL is absent."""
        env = dict(os.environ)
        env.pop("DATABASE_URL", None)
        with patch.dict(os.environ, env, clear=True):
            from mentat.api.singletons import _get_shared_backend
            with pytest.raises(ValueError, match="DATABASE_URL is required"):
                _get_shared_backend()

    def test_raises_with_empty_database_url(self):
        """_get_shared_backend() raises when DATABASE_URL is empty."""
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            from mentat.api.singletons import _get_shared_backend
            with pytest.raises(ValueError, match="DATABASE_URL is required"):
                _get_shared_backend()

    def test_returns_backend_in_pg_mode(self):
        """When DATABASE_URL is postgresql://, returns a backend."""
        mock_backend = _make_mock_backend()

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
            with patch("mentat.db.factory.get_backend", return_value=mock_backend):
                from mentat.api.singletons import _get_shared_backend
                result = _get_shared_backend()
                assert result is not None
                assert result.dialect == "postgresql"


# ---------------------------------------------------------------------------
# _ensure_shared_backend_shutdown
# ---------------------------------------------------------------------------


class TestEnsureSharedBackendShutdown:
    def setup_method(self):
        _singletons_mod()._shared_backend_shutdown_registered = False

    def teardown_method(self):
        _singletons_mod()._shared_backend_shutdown_registered = False

    def test_registers_close_backend_exactly_once(self):
        """Registers close_backend on first call, then is idempotent."""
        with patch("mentat.api.lifespan.register_shutdown") as mock_register:
            from mentat.api.singletons import _ensure_shared_backend_shutdown
            _singletons_mod()._shared_backend_shutdown_registered = False
            _ensure_shared_backend_shutdown()
            _ensure_shared_backend_shutdown()
            _ensure_shared_backend_shutdown()
            assert mock_register.call_count == 1
            from mentat.db.factory import close_backend
            mock_register.assert_called_once_with(close_backend)


# ---------------------------------------------------------------------------
# Singleton factories in PostgreSQL mode (mocked)
# ---------------------------------------------------------------------------


class TestSingletonsInPgMode:
    """All singletons require a backend — no SQLite fallback."""

    def setup_method(self):
        reset_config()
        reset_backend()
        _reset_app_state()
        self._mock_backend = _make_mock_backend()

    def teardown_method(self):
        _reset_app_state()
        reset_config()
        reset_backend()

    def _patch_pg(self):
        """Context manager that patches for PostgreSQL mode."""
        import contextlib

        @contextlib.contextmanager
        def _ctx():
            _reset_app_state()
            with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
                with patch("mentat.api.singletons._get_shared_backend", return_value=self._mock_backend):
                    with patch("mentat.api.lifespan.register_shutdown"):
                        yield
        return _ctx()

    def test_execution_db_uses_shared_backend(self):
        with self._patch_pg():
            db = _singletons_mod()._get_execution_db()
            assert db._backend is self._mock_backend

    def test_retraining_queue_uses_shared_backend(self):
        with self._patch_pg():
            q = _singletons_mod()._get_retraining_queue()
            assert q._backend is self._mock_backend

    def test_monitor_db_uses_shared_backend(self):
        with self._patch_pg():
            db = _singletons_mod()._get_monitor_db()
            assert db._backend is self._mock_backend

    def test_reputation_db_uses_shared_backend(self):
        with self._patch_pg():
            db = _singletons_mod()._get_reputation_db()
            assert db._backend is self._mock_backend

    def test_feature_store_uses_shared_backend(self):
        with self._patch_pg():
            db = _singletons_mod()._get_feature_store_db()
            assert db._backend is self._mock_backend

    def test_portfolio_tracker_uses_shared_backend(self):
        with self._patch_pg():
            tracker = _singletons_mod()._get_portfolio_tracker()
            assert tracker._backend is self._mock_backend

    def test_rebalancing_reactor_uses_shared_backend(self):
        with self._patch_pg():
            reactor = _singletons_mod()._get_rebalancing_reactor()
            assert reactor._backend is self._mock_backend

    def test_singleton_is_reused(self):
        """Calling the same factory twice returns the same instance."""
        with self._patch_pg():
            db1 = _singletons_mod()._get_execution_db()
            db2 = _singletons_mod()._get_execution_db()
            assert db1 is db2

    def test_shutdown_registered_when_backend_used(self):
        """_ensure_shared_backend_shutdown is called when any singleton is created."""
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
            with patch("mentat.api.singletons._get_shared_backend", return_value=self._mock_backend):
                with patch("mentat.api.lifespan.register_shutdown") as mock_register:
                    _reset_app_state()
                    _singletons_mod()._get_monitor_db()
                    # register_shutdown should have been called at least once
                    assert mock_register.call_count >= 1
