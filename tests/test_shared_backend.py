"""Tests for shared backend wiring in app.py (Phase E hardening).

Verifies _get_shared_backend() and _ensure_shared_backend_shutdown() behave
correctly in both SQLite (default) and PostgreSQL modes.
"""

from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

from mentat.db.config import reset_config
from mentat.db.factory import reset_backend


def _app_mod():
    """Get the mentat.api.app module (not the FastAPI app object)."""
    import mentat.api.app  # noqa: F401 — ensure loaded
    return sys.modules["mentat.api.app"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _reset_app_state():
    """Reset all singleton state that app.py caches."""
    app_mod = _app_mod()
    app_mod._shared_backend_shutdown_registered = False
    # Reset singleton factories by removing _instance attributes
    for fn_name in (
        "_get_monitor_db",
        "_get_reputation_db",
        "_get_execution_db",
        "_get_retraining_queue",
        "_get_rebalancing_reactor",
        "_get_portfolio_tracker",
        "_get_feature_store_db",
    ):
        fn = getattr(app_mod, fn_name, None)
        if fn and hasattr(fn, "_instance"):
            # Close if possible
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

    def test_returns_none_in_sqlite_mode(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            from mentat.api.app import _get_shared_backend
            result = _get_shared_backend()
            assert result is None

    def test_returns_none_without_database_url(self):
        env = dict(os.environ)
        env.pop("DATABASE_URL", None)
        with patch.dict(os.environ, env, clear=True):
            from mentat.api.app import _get_shared_backend
            result = _get_shared_backend()
            assert result is None

    def test_returns_backend_in_pg_mode(self):
        """When DATABASE_URL is postgresql://, returns a backend."""
        mock_backend = MagicMock()
        mock_backend.dialect = "postgresql"

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
            with patch("mentat.db.factory.get_backend", return_value=mock_backend):
                from mentat.api.app import _get_shared_backend
                result = _get_shared_backend()
                assert result is not None
                assert result.dialect == "postgresql"


# ---------------------------------------------------------------------------
# _ensure_shared_backend_shutdown
# ---------------------------------------------------------------------------


class TestEnsureSharedBackendShutdown:
    def setup_method(self):
        import mentat.api.app as app_mod
        app_mod._shared_backend_shutdown_registered = False

    def teardown_method(self):
        import mentat.api.app as app_mod
        app_mod._shared_backend_shutdown_registered = False

    def test_registers_close_backend_exactly_once(self):
        """Registers close_backend on first call, then is idempotent."""
        with patch("mentat.api.app.register_shutdown") as mock_register:
            from mentat.api.app import _ensure_shared_backend_shutdown
            _ensure_shared_backend_shutdown()
            _ensure_shared_backend_shutdown()
            _ensure_shared_backend_shutdown()
            # Should only register once
            assert mock_register.call_count == 1
            # Verify the registered callback is close_backend
            from mentat.db.factory import close_backend
            mock_register.assert_called_once_with(close_backend)


# ---------------------------------------------------------------------------
# Singleton factories in SQLite mode
# ---------------------------------------------------------------------------


class TestSingletonsInSqliteMode:
    """In SQLite mode (no DATABASE_URL), singletons create their own backends."""

    def setup_method(self):
        reset_config()
        reset_backend()
        _reset_app_state()

    def teardown_method(self):
        _reset_app_state()
        reset_config()
        reset_backend()

    def test_execution_db_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "MENTAT_EXECUTION_DB": ":memory:"}, clear=False):
            with patch("mentat.api.app.register_shutdown"):
                from mentat.api.app import _get_execution_db
                db = _get_execution_db()
                assert db._owns_backend is True
                assert db._backend.dialect == "sqlite"

    def test_retraining_queue_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "MENTAT_RETRAINING_DB": ":memory:"}, clear=False):
            with patch("mentat.api.app.register_shutdown"):
                from mentat.api.app import _get_retraining_queue
                q = _get_retraining_queue()
                assert q._owns_backend is True
                assert q._backend.dialect == "sqlite"

    def test_monitor_db_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "MENTAT_MONITOR_DB": ":memory:"}, clear=False):
            with patch("mentat.api.app.register_shutdown"):
                from mentat.api.app import _get_monitor_db
                db = _get_monitor_db()
                assert db._owns_backend is True
                assert db._backend.dialect == "sqlite"

    def test_reputation_db_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "MENTAT_REPUTATION_DB": ":memory:"}, clear=False):
            with patch("mentat.api.app.register_shutdown"):
                from mentat.api.app import _get_reputation_db
                db = _get_reputation_db()
                assert db._owns_backend is True
                assert db._backend.dialect == "sqlite"

    def test_feature_store_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with patch("mentat.api.app.register_shutdown"):
                from mentat.api.app import _get_feature_store_db
                db = _get_feature_store_db()
                assert db._owns_backend is True
                assert db._backend.dialect == "sqlite"

    def test_portfolio_tracker_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "MENTAT_PORTFOLIO_TRACKER_DB": ":memory:"}, clear=False):
            with patch("mentat.api.app.register_shutdown"):
                from mentat.api.app import _get_portfolio_tracker
                tracker = _get_portfolio_tracker()
                assert tracker._owns_backend is True
                assert tracker._backend.dialect == "sqlite"

    def test_rebalancing_reactor_creates_own_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "MENTAT_REBALANCE_DB": ":memory:"}, clear=False):
            from mentat.api.app import _get_rebalancing_reactor
            reactor = _get_rebalancing_reactor()
            assert reactor._owns_backend is True
            assert reactor._backend.dialect == "sqlite"


# ---------------------------------------------------------------------------
# Singleton factories in PostgreSQL mode (mocked)
# ---------------------------------------------------------------------------


class TestSingletonsInPgMode:
    """When DATABASE_URL is set, singletons use the shared backend."""

    def setup_method(self):
        reset_config()
        reset_backend()
        _reset_app_state()
        self._mock_backend = MagicMock()
        self._mock_backend.dialect = "postgresql"
        self._mock_backend.is_closed = False
        # execute_script must not fail (modules call it during init)
        self._mock_backend.execute_script = MagicMock()
        self._mock_backend.fetch_all = MagicMock(return_value=[])

    def teardown_method(self):
        _reset_app_state()
        reset_config()
        reset_backend()

    def _patch_pg(self):
        """Context manager that patches for PostgreSQL mode."""
        import contextlib

        @contextlib.contextmanager
        def _ctx():
            # Must reset singleton INSIDE the context to ensure mock is active
            _reset_app_state()
            with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
                with patch("mentat.api.app._get_shared_backend", return_value=self._mock_backend):
                    with patch("mentat.api.app.register_shutdown"):
                        yield
        return _ctx()

    def test_execution_db_uses_shared_backend(self):
        with self._patch_pg():
            with patch.dict(os.environ, {"MENTAT_EXECUTION_DB": ":memory:"}, clear=False):
                db = _app_mod()._get_execution_db()
                assert db._backend is self._mock_backend
                assert db._owns_backend is False

    def test_retraining_queue_uses_shared_backend(self):
        with self._patch_pg():
            with patch.dict(os.environ, {"MENTAT_RETRAINING_DB": ":memory:"}, clear=False):
                q = _app_mod()._get_retraining_queue()
                assert q._backend is self._mock_backend
                assert q._owns_backend is False

    def test_monitor_db_uses_shared_backend(self):
        with self._patch_pg():
            with patch.dict(os.environ, {"MENTAT_MONITOR_DB": ":memory:"}, clear=False):
                db = _app_mod()._get_monitor_db()
                assert db._backend is self._mock_backend
                assert db._owns_backend is False

    def test_reputation_db_uses_shared_backend(self):
        with self._patch_pg():
            with patch.dict(os.environ, {"MENTAT_REPUTATION_DB": ":memory:"}, clear=False):
                db = _app_mod()._get_reputation_db()
                assert db._backend is self._mock_backend
                assert db._owns_backend is False

    def test_feature_store_uses_shared_backend(self):
        with self._patch_pg():
            db = _app_mod()._get_feature_store_db()
            assert db._backend is self._mock_backend
            assert db._owns_backend is False

    def test_portfolio_tracker_uses_shared_backend(self):
        with self._patch_pg():
            with patch.dict(os.environ, {"MENTAT_PORTFOLIO_TRACKER_DB": ":memory:"}, clear=False):
                tracker = _app_mod()._get_portfolio_tracker()
                assert tracker._backend is self._mock_backend
                assert tracker._owns_backend is False

    def test_rebalancing_reactor_uses_shared_backend(self):
        with self._patch_pg():
            with patch.dict(os.environ, {"MENTAT_REBALANCE_DB": ":memory:"}, clear=False):
                reactor = _app_mod()._get_rebalancing_reactor()
                assert reactor._backend is self._mock_backend
                assert reactor._owns_backend is False
