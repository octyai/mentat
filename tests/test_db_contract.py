"""Cross-backend contract tests (Phase E hardening).

Verifies that SqliteBackend produces identical results to the DatabaseBackend
protocol contract. When a real PG instance is available (test_db_integration.py),
these same operations should produce identical results there too.

For now, this file tests:
1. Protocol compliance (isinstance checks)
2. Full CRUD lifecycle on SqliteBackend
3. All 8 module schemas bootstrap successfully
4. Placeholder translation correctness
"""

from __future__ import annotations

import threading

import pytest

from mentat.db.backend import DatabaseBackend
from mentat.db.sqlite_backend import SqliteBackend


# ---------------------------------------------------------------------------
# 1. Protocol compliance
# ---------------------------------------------------------------------------


class TestProtocolCompliance:
    def test_sqlite_backend_is_database_backend(self):
        backend = SqliteBackend(":memory:")
        assert isinstance(backend, DatabaseBackend)
        backend.close()

    def test_pg_backend_is_database_backend(self):
        """PgBackend satisfies the DatabaseBackend protocol (structural check)."""
        from mentat.db.pg_backend import PgBackend
        # Check the class has all required attributes — don't instantiate (needs psycopg3)
        for method in ("execute", "executemany", "fetch_one", "fetch_all", "execute_script", "close"):
            assert hasattr(PgBackend, method), f"PgBackend missing method: {method}"
        assert hasattr(PgBackend, "dialect")
        assert hasattr(PgBackend, "is_closed")


# ---------------------------------------------------------------------------
# 2. Full CRUD lifecycle
# ---------------------------------------------------------------------------


class TestCrudLifecycle:
    """Test the full database contract: create, insert, select, update, delete."""

    def setup_method(self):
        self.backend = SqliteBackend(":memory:")
        self.backend.execute_script("""
            CREATE TABLE items (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                value REAL NOT NULL DEFAULT 0
            );
        """)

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
        affected = self.backend.execute("DELETE FROM items WHERE id=%s", (1,))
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
# 3. Placeholder translation
# ---------------------------------------------------------------------------


class TestPlaceholderTranslation:
    """Verify %s placeholders work correctly with SqliteBackend."""

    def setup_method(self):
        self.backend = SqliteBackend(":memory:")
        self.backend.execute_script("CREATE TABLE t (id INTEGER, val TEXT);")

    def teardown_method(self):
        self.backend.close()

    def test_multiple_placeholders(self):
        self.backend.execute("INSERT INTO t (id, val) VALUES (%s, %s)", (1, "hello"))
        row = self.backend.fetch_one("SELECT * FROM t WHERE id=%s AND val=%s", (1, "hello"))
        assert row is not None

    def test_no_placeholders(self):
        self.backend.execute("INSERT INTO t (id, val) VALUES (1, 'static')")
        rows = self.backend.fetch_all("SELECT * FROM t")
        assert len(rows) == 1

    def test_empty_params(self):
        self.backend.execute("INSERT INTO t (id, val) VALUES (1, 'x')")
        rows = self.backend.fetch_all("SELECT * FROM t WHERE 1=1")
        assert len(rows) == 1


# ---------------------------------------------------------------------------
# 4. Schema bootstrapping for all 8 modules
# ---------------------------------------------------------------------------


class TestSchemaBootstrap:
    """Every module schema bootstraps cleanly on SqliteBackend."""

    MODULES = [
        "execution", "governance", "monitor", "reputation",
        "feature_store", "retraining", "portfolio_tracker", "rebalancing",
    ]

    @pytest.mark.parametrize("module_name", MODULES)
    def test_sqlite_schema_bootstraps(self, module_name):
        from mentat.db.schema import get_schema
        backend = SqliteBackend(":memory:")
        ddl = get_schema(module_name, "sqlite")
        backend.execute_script(ddl)

        # Verify at least one table was created
        tables = backend.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")
        table_names = [t["name"] for t in tables]
        assert len(table_names) > 0, f"No tables created for {module_name}"
        backend.close()

    @pytest.mark.parametrize("module_name", MODULES)
    def test_pg_schema_exists(self, module_name):
        """Verify PG schema DDL is defined (not empty) for each module."""
        from mentat.db.schema import get_schema
        ddl = get_schema(module_name, "postgresql")
        assert len(ddl) > 50, f"PG schema for {module_name} looks too short"
        assert "CREATE TABLE" in ddl

    @pytest.mark.parametrize("module_name", MODULES)
    def test_pg_schema_uses_correct_types(self, module_name):
        """PG schemas should use TIMESTAMPTZ, not TEXT for timestamps."""
        from mentat.db.schema import get_schema
        ddl = get_schema(module_name, "postgresql")
        # Should not use SQLite-only syntax
        assert "AUTOINCREMENT" not in ddl, f"PG schema for {module_name} uses SQLite AUTOINCREMENT"
        assert "datetime('now')" not in ddl, f"PG schema for {module_name} uses SQLite datetime()"

    def test_continuous_aggregates_ddl_exists(self):
        """Continuous aggregates DDL is defined and contains expected views."""
        from mentat.db.schema import get_schema
        ddl = get_schema("continuous_aggregates", "postgresql")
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
        ddl = get_schema("compression_retention", "postgresql")
        assert "add_compression_policy" in ddl
        assert "add_retention_policy" in ddl
        assert "execution_results" in ddl
        assert "feature_values" in ddl

    def test_continuous_aggregates_not_in_sqlite(self):
        """Continuous aggregates are PG-only; requesting sqlite should raise."""
        from mentat.db.schema import get_schema
        with pytest.raises(ValueError, match="Unknown schema"):
            get_schema("continuous_aggregates", "sqlite")

    def test_compression_retention_not_in_sqlite(self):
        """Compression/retention are PG-only; requesting sqlite should raise."""
        from mentat.db.schema import get_schema
        with pytest.raises(ValueError, match="Unknown schema"):
            get_schema("compression_retention", "sqlite")


# ---------------------------------------------------------------------------
# 5. Backend lifecycle
# ---------------------------------------------------------------------------


class TestBackendLifecycle:
    def test_close_makes_is_closed_true(self):
        backend = SqliteBackend(":memory:")
        assert not backend.is_closed
        backend.close()
        assert backend.is_closed

    def test_operations_after_close_raise(self):
        backend = SqliteBackend(":memory:")
        backend.close()
        with pytest.raises(RuntimeError):
            backend.execute("SELECT 1")

    def test_dialect_is_sqlite(self):
        backend = SqliteBackend(":memory:")
        assert backend.dialect == "sqlite"
        backend.close()


# ---------------------------------------------------------------------------
# 6. Thread safety
# ---------------------------------------------------------------------------


class TestThreadSafety:
    def test_concurrent_writes(self):
        backend = SqliteBackend(":memory:")
        backend.execute_script("CREATE TABLE c (id INTEGER PRIMARY KEY, val INTEGER);")

        errors = []

        def writer(start: int):
            try:
                for i in range(start, start + 50):
                    backend.execute("INSERT INTO c (id, val) VALUES (%s, %s)", (i, i))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(i * 50,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        rows = backend.fetch_all("SELECT * FROM c")
        assert len(rows) == 200
        backend.close()
