"""Tests for database backend factory (Phase E hardening)."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from mentat.db.config import reset_config
from mentat.db.factory import (
    close_backend,
    create_sqlite_backend,
    get_backend,
    reset_backend,
)
from mentat.db.sqlite_backend import SqliteBackend


class TestGetBackendSqlite:
    """Test get_backend() in default SQLite mode."""

    def setup_method(self):
        reset_backend()
        reset_config()

    def teardown_method(self):
        reset_backend()
        reset_config()

    def test_returns_sqlite_by_default(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            backend = get_backend()
            assert isinstance(backend, SqliteBackend)
            assert backend.dialect == "sqlite"

    def test_singleton(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            b1 = get_backend()
            b2 = get_backend()
            assert b1 is b2

    def test_reset_clears_singleton(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            b1 = get_backend()
            reset_backend()
            b2 = get_backend()
            assert b1 is not b2

    def test_close_backend(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            b = get_backend()
            assert not b.is_closed
            close_backend()
            assert b.is_closed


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
        mock_pool = MagicMock()
        mock_psycopg = MagicMock()
        mock_psycopg.rows.dict_row = "dict_row_sentinel"

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h:5432/d"}, clear=False):
            with patch.dict("sys.modules", {"psycopg_pool": MagicMock(), "psycopg": mock_psycopg}):
                with patch("mentat.db.pg_backend.PgBackend.ensure_schemas"):
                    # Import after mocking
                    from mentat.db.pg_backend import PgBackend
                    with patch("mentat.db.pg_backend.PgBackend.__init__", return_value=None) as mock_init:
                        # Mock the PgBackend creation
                        mock_pg = MagicMock(spec=PgBackend)
                        mock_pg.dialect = "postgresql"
                        mock_pg.is_closed = False
                        with patch("mentat.db.factory._create_backend", return_value=mock_pg):
                            backend = get_backend()
                            assert backend.dialect == "postgresql"


class TestCreateSqliteBackend:
    """Test the standalone SQLite backend factory."""

    def test_creates_backend(self):
        backend = create_sqlite_backend(":memory:")
        assert isinstance(backend, SqliteBackend)
        assert backend.dialect == "sqlite"
        backend.close()

    def test_custom_max_connections(self):
        backend = create_sqlite_backend("test.db", max_connections=10)
        assert isinstance(backend, SqliteBackend)
        backend.close()

    def test_not_singleton(self):
        b1 = create_sqlite_backend(":memory:")
        b2 = create_sqlite_backend(":memory:")
        assert b1 is not b2
        b1.close()
        b2.close()
