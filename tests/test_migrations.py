"""Tests for database migration framework (M-PRD-111)."""

from __future__ import annotations

from mentat.db.sqlite_backend import SqliteBackend


# ---------------------------------------------------------------------------
# 1. Migration lifecycle
# ---------------------------------------------------------------------------

def test_migration_lifecycle():
    """Migrations apply in order and record in _schema_versions."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create_table", sql="CREATE TABLE IF NOT EXISTS t1 (id INTEGER PRIMARY KEY, name TEXT);")
    runner.add_migration(2, "add_column", sql="ALTER TABLE t1 ADD COLUMN value REAL DEFAULT 0;")

    backend = SqliteBackend(":memory:")
    results = runner.run(backend)
    assert len(results) == 2
    assert results[0]["version"] == 1
    assert results[0]["status"] == "applied"
    assert results[1]["version"] == 2
    assert results[1]["status"] == "applied"

    # Verify table exists
    rows = backend.fetch_all("SELECT * FROM t1")
    assert rows == []
    backend.close()


# ---------------------------------------------------------------------------
# 2. Idempotency
# ---------------------------------------------------------------------------

def test_migration_idempotent():
    """Running migrations twice only applies once."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create_table", sql="CREATE TABLE IF NOT EXISTS t1 (id INTEGER);")

    backend = SqliteBackend(":memory:")
    r1 = runner.run(backend)
    assert len(r1) == 1
    r2 = runner.run(backend)
    assert len(r2) == 0  # Nothing to apply
    backend.close()


# ---------------------------------------------------------------------------
# 3. Data preservation
# ---------------------------------------------------------------------------

def test_migration_preserves_data():
    """Adding a column preserves existing data."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create", sql="CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT);")

    backend = SqliteBackend(":memory:")
    runner.run(backend)
    backend.execute("INSERT INTO items (id, name) VALUES (%s, %s)", (1, "hello"))

    # Add migration v2
    runner.add_migration(2, "add_col", sql="ALTER TABLE items ADD COLUMN score REAL DEFAULT 0;")
    runner.run(backend)

    row = backend.fetch_one("SELECT * FROM items WHERE id=%s", (1,))
    assert row["name"] == "hello"
    assert row["score"] == 0.0
    backend.close()


# ---------------------------------------------------------------------------
# 4. Status reporting
# ---------------------------------------------------------------------------

def test_migration_status():
    """get_status returns correct counts."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "v1", sql="CREATE TABLE IF NOT EXISTS s1 (id INTEGER);")
    runner.add_migration(2, "v2", sql="CREATE TABLE IF NOT EXISTS s2 (id INTEGER);")

    backend = SqliteBackend(":memory:")

    status = runner.get_status(backend)
    assert status["pending_count"] == 2
    assert status["applied_count"] == 0

    runner.run(backend)
    status = runner.get_status(backend)
    assert status["pending_count"] == 0
    assert status["applied_count"] == 2
    assert status["latest_version"] == 2
    backend.close()


# ---------------------------------------------------------------------------
# 5. Governance migrations produce correct schema
# ---------------------------------------------------------------------------

def test_governance_migrations():
    """Governance migrations create all expected tables."""
    from mentat.migrations.runner import _governance_migrations
    runner = _governance_migrations()
    backend = SqliteBackend(":memory:")
    runner.run(backend)

    # Check tables exist
    tables = backend.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")
    table_names = {r["name"] for r in tables if not r["name"].startswith("_")}
    assert "audit_log" in table_names
    assert "model_lineage" in table_names
    assert "promotion_decisions" in table_names
    assert "model_cards" in table_names

    # Check severity column exists (part of initial schema now)
    cols = backend.fetch_all("PRAGMA table_info(audit_log)")
    col_names = {c["name"] for c in cols}
    assert "severity" in col_names
    backend.close()


# ---------------------------------------------------------------------------
# 6. All database runners
# ---------------------------------------------------------------------------

def test_all_runners_apply():
    """All database migration runners apply without error."""
    from mentat.migrations.runner import get_all_runners
    runners = get_all_runners()
    assert len(runners) == 8  # governance, execution, retraining, monitor, reputation, feature_store, portfolio_tracker, rebalancing
    for name, runner in runners.items():
        backend = SqliteBackend(":memory:")
        results = runner.run(backend)
        assert all(r["status"] == "applied" for r in results), f"{name} migration failed"
        backend.close()


# ---------------------------------------------------------------------------
# 7. Migration schemas match schema.py
# ---------------------------------------------------------------------------

def test_migration_schemas_match_module_schemas():
    """Migration initial schemas produce the same tables as schema.py bootstrapping."""
    from mentat.db.schema import get_schema
    from mentat.migrations.runner import get_all_runners

    runners = get_all_runners()

    for name, runner in runners.items():
        # Apply migrations to one backend
        migrated = SqliteBackend(":memory:")
        runner.run(migrated)
        migrated_tables = {
            r["name"]
            for r in migrated.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")
            if not r["name"].startswith("_")
        }

        # Bootstrap schema.py on another backend
        bootstrapped = SqliteBackend(":memory:")
        bootstrapped.execute_script(get_schema(name, "sqlite"))
        bootstrapped_tables = {
            r["name"]
            for r in bootstrapped.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")
        }

        assert migrated_tables == bootstrapped_tables, (
            f"Schema mismatch for {name}: "
            f"migration={sorted(migrated_tables)}, "
            f"bootstrap={sorted(bootstrapped_tables)}"
        )

        migrated.close()
        bootstrapped.close()
