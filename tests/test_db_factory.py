"""Tests for database backend factory (PG-only architecture)."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from mentat.db.config import reset_config
from mentat.db.factory import (
    close_backend,
    get_backend,
    reset_backend,
)


class TestGetBackendRequiresDatabaseUrl:
    """get_backend() requires DATABASE_URL; no SQLite fallback exists."""

    def setup_method(self):
        reset_backend()
        reset_config()

    def teardown_method(self):
        reset_backend()
        reset_config()

    def test_raises_without_database_url(self):
        """get_backend() raises when DATABASE_URL is absent."""
        env = dict(os.environ)
        env.pop("DATABASE_URL", None)
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(ValueError, match="DATABASE_URL is required"):
                get_backend()

    def test_raises_with_empty_database_url(self):
        """get_backend() raises when DATABASE_URL is empty string."""
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with pytest.raises(ValueError, match="DATABASE_URL is required"):
                get_backend()

    def test_raises_with_sqlite_url(self):
        """SQLite URLs are no longer accepted."""
        with patch.dict(os.environ, {"DATABASE_URL": "sqlite:///tmp/mentat"}, clear=False):
            with pytest.raises(ValueError):
                get_backend()


class TestGetBackendPostgresql:
    """Test get_backend() with PostgreSQL mode (mocked psycopg3)."""

    def setup_method(self):
        reset_backend()
        reset_config()

    def teardown_method(self):
        reset_backend()
        reset_config()

    def test_returns_pg_backend(self):
        """When DATABASE_URL is postgresql://, get_backend() returns PgBackend."""
        mock_pg = MagicMock()
        mock_pg.dialect = "postgresql"
        mock_pg.is_closed = False

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h:5432/d"}, clear=False):
            with patch("mentat.db.factory._create_backend", return_value=mock_pg):
                backend = get_backend()
                assert backend.dialect == "postgresql"

    def test_singleton(self):
        """get_backend() returns the same instance on repeated calls."""
        mock_pg = MagicMock()
        mock_pg.dialect = "postgresql"
        mock_pg.is_closed = False

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h:5432/d"}, clear=False):
            with patch("mentat.db.factory._create_backend", return_value=mock_pg):
                b1 = get_backend()
                b2 = get_backend()
                assert b1 is b2

    def test_reset_clears_singleton(self):
        """reset_backend() forces the next call to create a fresh instance."""
        mock_pg1 = MagicMock()
        mock_pg1.dialect = "postgresql"
        mock_pg1.is_closed = False
        mock_pg2 = MagicMock()
        mock_pg2.dialect = "postgresql"
        mock_pg2.is_closed = False

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h:5432/d"}, clear=False):
            with patch("mentat.db.factory._create_backend", side_effect=[mock_pg1, mock_pg2]):
                b1 = get_backend()
                reset_backend()
                reset_config()
                b2 = get_backend()
                assert b1 is not b2

    def test_close_backend(self):
        """close_backend() calls close() on the active backend."""
        mock_pg = MagicMock()
        mock_pg.dialect = "postgresql"
        mock_pg.is_closed = False

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h:5432/d"}, clear=False):
            with patch("mentat.db.factory._create_backend", return_value=mock_pg):
                get_backend()
                close_backend()
                mock_pg.close.assert_called_once()


class TestNoSqliteBackend:
    """Verify the SQLite factory helpers no longer exist."""

    def test_create_sqlite_backend_not_importable(self):
        """create_sqlite_backend has been removed from the factory."""
        import mentat.db.factory as factory_mod
        assert not hasattr(factory_mod, "create_sqlite_backend"), (
            "create_sqlite_backend should have been removed from factory"
        )

    def test_sqlite_backend_module_gone(self):
        """SqliteBackend module no longer exists."""
        import importlib
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module("mentat.db.sqlite_backend")

    def test_connection_pool_module_gone(self):
        """ConnectionPool module no longer exists."""
        import importlib
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module("mentat.execution.pool")
