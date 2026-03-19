"""Cross-backend contract tests (PG-only architecture).

Tests:
1. Protocol compliance via MockBackend (no live DB required)
2. Full CRUD lifecycle on MockBackend
3. All 8 module schemas are defined and PG-only
4. Schema DDL correctness checks
5. Backend lifecycle via MockBackend
6. PgBackend structural checks (class has all required methods)

PgBackend integration tests (marked skipif) require a live PostgreSQL instance.
"""

from __future__ import annotations

import pytest

from mentat.db.backend import DatabaseBackend


# ---------------------------------------------------------------------------
# Shared MockBackend — satisfies DatabaseBackend protocol in tests
# ---------------------------------------------------------------------------


class MockBackend:
    """In-memory mock backend for unit tests."""

    def __init__(self):
        self._closed = False
        self._store: list[tuple] = []  # rows: (id, name, value)
        self._schema_created = False

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("backend is closed")
        sql_upper = sql.strip().upper()
        if sql_upper.startswith("INSERT INTO ITEMS"):
            self._store.append(params)
            return 1
        if sql_upper.startswith("UPDATE ITEMS"):
            # UPDATE items SET value=%s WHERE id=%s
            new_val, target_id = params
            count = 0
            for i, row in enumerate(self._store):
                if row[0] == target_id:
                    self._store[i] = (row[0], row[1], new_val)
                    count += 1
            return count
        if sql_upper.startswith("DELETE FROM ITEMS"):
            target_val = params[0] if params else None
            before = len(self._store)
            if target_val is not None:
                self._store = [r for r in self._store if r[2] != target_val]
            else:
                # DELETE WHERE id=%s
                target_id = params[0]
                self._store = [r for r in self._store if r[0] != target_id]
            return before - len(self._store)
        return 0

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        count = 0
        for p in params_list:
            count += self.execute(sql, p)
        return count

    def fetch_one(self, sql: str, params: tuple = ()) -> dict | None:
        if self._closed:
            raise RuntimeError("backend is closed")
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        if self._closed:
            raise RuntimeError("backend is closed")
        sql_upper = sql.strip().upper()
        if "FROM ITEMS" not in sql_upper:
            return []
        rows = self._store
        # Filter by id if WHERE id=%s
        if "WHERE ID=" in sql_upper.replace(" ", "") and params:
            rows = [r for r in rows if r[0] == params[0]]
        # Filter by id AND val
        elif "WHERE ID=" in sql_upper and "AND" in sql_upper and params:
            rows = [r for r in rows if r[0] == params[0] and r[1] == params[1]]
        # Filter by value
        elif "WHERE VALUE=" in sql_upper.replace(" ", "") and params:
            rows = [r for r in rows if r[2] == params[0]]
        # ORDER BY id
        if "ORDER BY ID" in sql_upper:
            rows = sorted(rows, key=lambda r: r[0])
        return [{"id": r[0], "name": r[1], "value": r[2]} for r in rows]

    def execute_script(self, sql: str) -> None:
        if self._closed:
            raise RuntimeError("backend is closed")
        self._schema_created = True

    def close(self) -> None:
        self._closed = True

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed


# ---------------------------------------------------------------------------
# 1. Protocol compliance
# ---------------------------------------------------------------------------


class TestProtocolCompliance:
    def test_mock_backend_is_database_backend(self):
        """MockBackend satisfies the DatabaseBackend protocol."""
        backend = MockBackend()
        assert isinstance(backend, DatabaseBackend)
        backend.close()

    def test_pg_backend_has_required_methods(self):
        """PgBackend class has all required attributes (structural check, no instantiation)."""
        from mentat.db.pg_backend import PgBackend
        for method in ("execute", "executemany", "fetch_one", "fetch_all", "execute_script", "close"):
            assert hasattr(PgBackend, method), f"PgBackend missing method: {method}"
        assert hasattr(PgBackend, "dialect")
        assert hasattr(PgBackend, "is_closed")

    def test_pg_backend_is_database_backend_protocol(self):
        """PgBackend satisfies runtime_checkable DatabaseBackend protocol structurally."""
        from mentat.db.pg_backend import PgBackend
        # Can only check via runtime_checkable against an instance; just verify
        # the class interface matches without instantiation.
        for attr in ("execute", "executemany", "fetch_one", "fetch_all",
                     "execute_script", "close", "dialect", "is_closed"):
            assert hasattr(PgBackend, attr)

    def test_no_sqlite_backend(self):
        """SqliteBackend no longer exists."""
        import importlib
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module("mentat.db.sqlite_backend")


# ---------------------------------------------------------------------------
# 2. Full CRUD lifecycle on MockBackend
# ---------------------------------------------------------------------------


class TestCrudLifecycle:
    """Full database contract via MockBackend: create, insert, select, update, delete."""

    def setup_method(self):
        self.backend = MockBackend()
        self.backend.execute_script(
            "CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL, value REAL NOT NULL DEFAULT 0);"
        )

    def teardown_method(self):
        self.backend.close()

    def test_insert_and_fetch_one(self):
        self.backend.execute(
            "INSERT INTO items (id, name, value) VALUES (%s, %s, %s)",
            (1, "alpha", 10.5),
        )
        row = self.backend.fetch_one("SELECT * FROM items WHERE id=%s", (1,))
        assert row is not None
        assert row["id"] == 1
        assert row["name"] == "alpha"
        assert row["value"] == 10.5

    def test_fetch_one_not_found(self):
        row = self.backend.fetch_one("SELECT * FROM items WHERE id=%s", (999,))
        assert row is None

    def test_insert_and_fetch_all(self):
        self.backend.execute("INSERT INTO items (id, name, value) VALUES (%s, %s, %s)", (1, "a", 1.0))
        self.backend.execute("INSERT INTO items (id, name, value) VALUES (%s, %s, %s)", (2, "b", 2.0))
        self.backend.execute("INSERT INTO items (id, name, value) VALUES (%s, %s, %s)", (3, "c", 3.0))
        rows = self.backend.fetch_all("SELECT * FROM items ORDER BY id")
        assert len(rows) == 3
        assert rows[0]["name"] == "a"
        assert rows[2]["name"] == "c"

    def test_fetch_all_empty(self):
        rows = self.backend.fetch_all("SELECT * FROM items")
        assert rows == []

    def test_update(self):
        self.backend.execute("INSERT INTO items (id, name, value) VALUES (%s, %s, %s)", (1, "x", 0.0))
        affected = self.backend.execute("UPDATE items SET value=%s WHERE id=%s", (42.0, 1))
        assert affected == 1
        row = self.backend.fetch_one("SELECT * FROM items WHERE id=%s", (1,))
        assert row["value"] == 42.0

    def test_delete(self):
        self.backend.execute("INSERT INTO items (id, name, value) VALUES (%s, %s, %s)", (1, "x", 0.0))
        affected = self.backend.execute("DELETE FROM items WHERE value=%s", (0.0,))
        assert affected == 1
        rows = self.backend.fetch_all("SELECT * FROM items")
        assert rows == []

    def test_executemany(self):
        params = [(i, f"item_{i}", float(i)) for i in range(1, 11)]
        self.backend.executemany(
            "INSERT INTO items (id, name, value) VALUES (%s, %s, %s)",
            params,
        )
        rows = self.backend.fetch_all("SELECT * FROM items ORDER BY id")
        assert len(rows) == 10
        assert rows[0]["name"] == "item_1"
        assert rows[9]["name"] == "item_10"

    def test_execute_returns_rowcount(self):
        for i in range(5):
            self.backend.execute("INSERT INTO items (id, name, value) VALUES (%s, %s, %s)", (i, f"n{i}", 0.0))
        affected = self.backend.execute("DELETE FROM items WHERE value=%s", (0.0,))
        assert affected == 5


# ---------------------------------------------------------------------------
# 3. Schema — PG-only, all modules defined
# ---------------------------------------------------------------------------


MODULES = [
    "execution", "governance", "monitor", "reputation",
    "feature_store", "retraining", "portfolio_tracker", "rebalancing",
]


class TestSchemaPgOnly:
    """All schemas are PG-only; sqlite dialect is rejected."""

    @pytest.mark.parametrize("module_name", MODULES)
    def test_pg_schema_exists(self, module_name):
        """PG schema DDL is defined and non-trivial for each module."""
        from mentat.db.schema import get_schema
        ddl = get_schema(module_name)
        assert len(ddl) > 50, f"PG schema for {module_name} looks too short"
        assert "CREATE TABLE" in ddl

    @pytest.mark.parametrize("module_name", MODULES)
    def test_pg_schema_uses_correct_types(self, module_name):
        """PG schemas must not contain SQLite-only syntax."""
        from mentat.db.schema import get_schema
        ddl = get_schema(module_name)
        assert "AUTOINCREMENT" not in ddl, f"PG schema for {module_name} uses SQLite AUTOINCREMENT"
        assert "datetime('now')" not in ddl, f"PG schema for {module_name} uses SQLite datetime()"

    @pytest.mark.parametrize("module_name", MODULES)
    def test_sqlite_dialect_raises(self, module_name):
        """Requesting 'sqlite' dialect is rejected with ValueError."""
        from mentat.db.schema import get_schema
        with pytest.raises(ValueError, match="Unsupported dialect"):
            get_schema(module_name, "sqlite")

    def test_get_schema_default_dialect_is_pg(self):
        """get_schema() defaults to postgresql."""
        from mentat.db.schema import get_schema
        ddl = get_schema("governance")
        assert "CREATE TABLE" in ddl

    def test_unknown_schema_raises(self):
        from mentat.db.schema import get_schema
        with pytest.raises(ValueError, match="Unknown schema"):
            get_schema("nonexistent_module_xyz")

    def test_continuous_aggregates_ddl_exists(self):
        """Continuous aggregates DDL is defined and contains expected views."""
        from mentat.db.schema import get_schema
        ddl = get_schema("continuous_aggregates")
        assert "CREATE MATERIALIZED VIEW" in ddl
        assert "execution_pnl_hourly" in ddl
        assert "feature_drift_hourly" in ddl
        assert "leader_quality_daily" in ddl
        assert "audit_summary_daily" in ddl
        assert "reputation_trend_daily" in ddl
        assert "timescaledb.continuous" in ddl
        assert "add_continuous_aggregate_policy" in ddl

    def test_compression_retention_ddl_exists(self):
        """Compression and retention DDL is defined."""
        from mentat.db.schema import get_schema
        ddl = get_schema("compression_retention")
        assert "add_compression_policy" in ddl
        assert "add_retention_policy" in ddl
        assert "execution_results" in ddl
        assert "feature_values" in ddl

    def test_continuous_aggregates_sqlite_raises(self):
        from mentat.db.schema import get_schema
        with pytest.raises(ValueError):
            get_schema("continuous_aggregates", "sqlite")

    def test_compression_retention_sqlite_raises(self):
        from mentat.db.schema import get_schema
        with pytest.raises(ValueError):
            get_schema("compression_retention", "sqlite")


# ---------------------------------------------------------------------------
# 4. Backend lifecycle
# ---------------------------------------------------------------------------


class TestBackendLifecycle:
    def test_close_makes_is_closed_true(self):
        backend = MockBackend()
        assert not backend.is_closed
        backend.close()
        assert backend.is_closed

    def test_operations_after_close_raise(self):
        backend = MockBackend()
        backend.execute_script("CREATE TABLE items (id INTEGER, name TEXT, value REAL);")
        backend.close()
        with pytest.raises(RuntimeError):
            backend.execute("SELECT 1")

    def test_dialect_is_postgresql(self):
        backend = MockBackend()
        assert backend.dialect == "postgresql"
        backend.close()

    def test_execute_script_sets_schema_created(self):
        backend = MockBackend()
        assert not backend._schema_created
        backend.execute_script("CREATE TABLE t (id INTEGER);")
        assert backend._schema_created
        backend.close()


# ---------------------------------------------------------------------------
# 5. PgBackend integration tests (require live PostgreSQL)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not __import__("os").environ.get("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL not set — skipping live PG tests",
)
class TestPgBackendLive:
    """Live PgBackend tests. Set TEST_DATABASE_URL=postgresql://... to run."""

    def setup_method(self):
        import os
        from mentat.db.pg_backend import PgBackend
        url = os.environ["TEST_DATABASE_URL"]
        self.backend = PgBackend(conninfo=url, max_connections=2)

    def teardown_method(self):
        self.backend.close()

    def test_dialect_is_postgresql(self):
        assert self.backend.dialect == "postgresql"

    def test_is_database_backend(self):
        assert isinstance(self.backend, DatabaseBackend)

    def test_basic_crud(self):
        self.backend.execute_script(
            "CREATE TEMP TABLE pg_test_items (id INTEGER PRIMARY KEY, name TEXT, value REAL);"
        )
        self.backend.execute(
            "INSERT INTO pg_test_items (id, name, value) VALUES (%s, %s, %s)",
            (1, "pg_alpha", 99.9),
        )
        row = self.backend.fetch_one("SELECT * FROM pg_test_items WHERE id=%s", (1,))
        assert row is not None
        assert row["name"] == "pg_alpha"
        assert row["value"] == 99.9

    def test_close(self):
        assert not self.backend.is_closed
        self.backend.close()
        assert self.backend.is_closed
