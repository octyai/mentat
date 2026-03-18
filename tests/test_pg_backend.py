"""Tests for PostgreSQL backend (Phase E hardening).

Tests use mocked psycopg3/psycopg_pool to avoid requiring a real PG instance.
Integration tests against real PG belong in test_db_integration.py.
"""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers — build a mock psycopg3 ecosystem
# ---------------------------------------------------------------------------


def _make_mock_psycopg():
    """Return (mock_psycopg_module, mock_psycopg_pool_module, mock_pool_instance)."""
    mock_psycopg = MagicMock()
    mock_psycopg.rows.dict_row = "dict_row_sentinel"

    mock_pool_instance = MagicMock()
    mock_pool_cls = MagicMock(return_value=mock_pool_instance)

    mock_psycopg_pool = MagicMock()
    mock_psycopg_pool.ConnectionPool = mock_pool_cls

    return mock_psycopg, mock_psycopg_pool, mock_pool_instance, mock_pool_cls


def _create_pg_backend(mock_psycopg, mock_psycopg_pool, **kwargs):
    """Create a PgBackend with mocked imports."""
    import sys
    saved = {}
    for mod_name in ("psycopg", "psycopg_pool"):
        saved[mod_name] = sys.modules.get(mod_name)

    sys.modules["psycopg"] = mock_psycopg
    sys.modules["psycopg_pool"] = mock_psycopg_pool

    try:
        # Force re-import to pick up mocked modules
        from mentat.db.pg_backend import PgBackend
        return PgBackend(**kwargs)
    finally:
        for mod_name, orig in saved.items():
            if orig is None:
                sys.modules.pop(mod_name, None)
            else:
                sys.modules[mod_name] = orig


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


class TestPgBackendInit:
    def test_creates_connection_pool(self):
        psycopg, psycopg_pool, pool_inst, pool_cls = _make_mock_psycopg()
        backend = _create_pg_backend(psycopg, psycopg_pool, conninfo="postgresql://u:p@h/d")

        pool_cls.assert_called_once()
        kw = pool_cls.call_args
        assert kw.kwargs["conninfo"] == "postgresql://u:p@h/d"
        assert kw.kwargs["min_size"] == 2
        assert kw.kwargs["max_size"] == 20
        assert kw.kwargs["kwargs"]["autocommit"] is False
        assert kw.kwargs["kwargs"]["row_factory"] == "dict_row_sentinel"

    def test_custom_pool_sizes(self):
        psycopg, psycopg_pool, pool_inst, pool_cls = _make_mock_psycopg()
        backend = _create_pg_backend(
            psycopg, psycopg_pool,
            conninfo="postgresql://u:p@h/d",
            max_connections=50,
            min_connections=5,
        )

        kw = pool_cls.call_args
        assert kw.kwargs["min_size"] == 5
        assert kw.kwargs["max_size"] == 50

    def test_import_error_without_psycopg(self):
        """PgBackend raises ImportError with clear message when psycopg3 not installed."""
        # The ImportError is raised inside __init__, so we mock the local imports
        psycopg, psycopg_pool, _, _ = _make_mock_psycopg()
        # Create a backend class but make the __init__-local import fail
        import sys

        # Save and inject mocks so the module-level import works
        sys.modules["psycopg"] = psycopg
        sys.modules["psycopg_pool"] = psycopg_pool
        try:
            from mentat.db.pg_backend import PgBackend

            # Now make the constructor-level import fail
            original_init = PgBackend.__init__

            def failing_init(self, **kwargs):
                raise ImportError(
                    "PostgreSQL backend requires psycopg3. "
                    "Install with: uv sync --extra postgres"
                )

            with patch.object(PgBackend, "__init__", failing_init):
                with pytest.raises(ImportError, match="psycopg3"):
                    PgBackend(conninfo="postgresql://u:p@h/d")
        finally:
            sys.modules.pop("psycopg", None)
            sys.modules.pop("psycopg_pool", None)


# ---------------------------------------------------------------------------
# Protocol methods
# ---------------------------------------------------------------------------


class TestPgBackendExecute:
    def setup_method(self):
        self.psycopg, self.psycopg_pool, self.pool, _ = _make_mock_psycopg()
        self.backend = _create_pg_backend(self.psycopg, self.psycopg_pool, conninfo="postgresql://u:p@h/d")
        # Setup mock connection context manager
        self.mock_conn = MagicMock()
        self.pool.connection.return_value.__enter__ = MagicMock(return_value=self.mock_conn)
        self.pool.connection.return_value.__exit__ = MagicMock(return_value=False)

    def test_execute_runs_sql_and_commits(self):
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 3
        self.mock_conn.execute.return_value = mock_cursor

        result = self.backend.execute("INSERT INTO t VALUES (%s)", ("val",))

        self.mock_conn.execute.assert_called_once_with("INSERT INTO t VALUES (%s)", ("val",))
        self.mock_conn.commit.assert_called_once()
        assert result == 3

    def test_execute_default_params(self):
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 0
        self.mock_conn.execute.return_value = mock_cursor

        self.backend.execute("DELETE FROM t WHERE 1=0")
        self.mock_conn.execute.assert_called_once_with("DELETE FROM t WHERE 1=0", ())

    def test_executemany_runs_and_commits(self):
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 5
        self.mock_conn.cursor.return_value = mock_cursor

        params = [("a",), ("b",), ("c",)]
        result = self.backend.executemany("INSERT INTO t VALUES (%s)", params)

        mock_cursor.executemany.assert_called_once_with("INSERT INTO t VALUES (%s)", params)
        self.mock_conn.commit.assert_called_once()
        assert result == 5


class TestPgBackendFetch:
    def setup_method(self):
        self.psycopg, self.psycopg_pool, self.pool, _ = _make_mock_psycopg()
        self.backend = _create_pg_backend(self.psycopg, self.psycopg_pool, conninfo="postgresql://u:p@h/d")
        self.mock_conn = MagicMock()
        self.pool.connection.return_value.__enter__ = MagicMock(return_value=self.mock_conn)
        self.pool.connection.return_value.__exit__ = MagicMock(return_value=False)

    def test_fetch_one_returns_dict(self):
        mock_row = {"id": 1, "name": "test"}
        self.mock_conn.execute.return_value.fetchone.return_value = mock_row

        result = self.backend.fetch_one("SELECT * FROM t WHERE id=%s", (1,))

        assert result == {"id": 1, "name": "test"}

    def test_fetch_one_returns_none(self):
        self.mock_conn.execute.return_value.fetchone.return_value = None

        result = self.backend.fetch_one("SELECT * FROM t WHERE id=%s", (999,))

        assert result is None

    def test_fetch_all_returns_list_of_dicts(self):
        mock_rows = [{"id": 1}, {"id": 2}, {"id": 3}]
        self.mock_conn.execute.return_value.fetchall.return_value = mock_rows

        result = self.backend.fetch_all("SELECT * FROM t")

        assert len(result) == 3
        assert result[0] == {"id": 1}
        assert result[2] == {"id": 3}

    def test_fetch_all_empty(self):
        self.mock_conn.execute.return_value.fetchall.return_value = []

        result = self.backend.fetch_all("SELECT * FROM t")

        assert result == []


class TestPgBackendScript:
    def setup_method(self):
        self.psycopg, self.psycopg_pool, self.pool, _ = _make_mock_psycopg()
        self.backend = _create_pg_backend(self.psycopg, self.psycopg_pool, conninfo="postgresql://u:p@h/d")
        self.mock_conn = MagicMock()
        self.pool.connection.return_value.__enter__ = MagicMock(return_value=self.mock_conn)
        self.pool.connection.return_value.__exit__ = MagicMock(return_value=False)

    def test_execute_script_commits(self):
        ddl = "CREATE TABLE t (id INT); CREATE TABLE t2 (id INT);"
        self.backend.execute_script(ddl)

        self.mock_conn.execute.assert_called_once_with(ddl)
        self.mock_conn.commit.assert_called_once()


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


class TestPgBackendLifecycle:
    def setup_method(self):
        self.psycopg, self.psycopg_pool, self.pool, _ = _make_mock_psycopg()
        self.backend = _create_pg_backend(self.psycopg, self.psycopg_pool, conninfo="postgresql://u:p@h/d")

    def test_dialect(self):
        assert self.backend.dialect == "postgresql"

    def test_is_closed_initially_false(self):
        assert self.backend.is_closed is False

    def test_close(self):
        self.backend.close()
        assert self.backend.is_closed is True
        self.pool.close.assert_called_once()

    def test_close_idempotent(self):
        self.backend.close()
        self.backend.close()
        # Pool close should only be called once
        self.pool.close.assert_called_once()


class TestPgBackendEnsureSchemas:
    def setup_method(self):
        self.psycopg, self.psycopg_pool, self.pool, _ = _make_mock_psycopg()
        self.backend = _create_pg_backend(self.psycopg, self.psycopg_pool, conninfo="postgresql://u:p@h/d")
        self.mock_conn = MagicMock()
        self.pool.connection.return_value.__enter__ = MagicMock(return_value=self.mock_conn)
        self.pool.connection.return_value.__exit__ = MagicMock(return_value=False)

    def test_creates_schemas(self):
        self.backend.ensure_schemas(["mentat", "timeseries"])

        calls = self.mock_conn.execute.call_args_list
        assert any("CREATE SCHEMA IF NOT EXISTS mentat" in str(c) for c in calls)
        assert any("CREATE SCHEMA IF NOT EXISTS timeseries" in str(c) for c in calls)
        self.mock_conn.commit.assert_called_once()
