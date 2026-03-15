"""Tests for database migration framework (M-PRD-111)."""

from __future__ import annotations

import sqlite3


# ---------------------------------------------------------------------------
# 1. Migration lifecycle
# ---------------------------------------------------------------------------

def test_migration_lifecycle():
    """Migrations apply in order and record in _schema_versions."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create_table", sql="CREATE TABLE IF NOT EXISTS t1 (id INTEGER PRIMARY KEY, name TEXT);")
    runner.add_migration(2, "add_column", sql="ALTER TABLE t1 ADD COLUMN value REAL DEFAULT 0;")

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    results = runner.run(conn)
    assert len(results) == 2
    assert results[0]["version"] == 1
    assert results[0]["status"] == "applied"
    assert results[1]["version"] == 2
    assert results[1]["status"] == "applied"

    # Verify table exists
    rows = conn.execute("SELECT * FROM t1").fetchall()
    assert rows == []
    conn.close()


# ---------------------------------------------------------------------------
# 2. Idempotency
# ---------------------------------------------------------------------------

def test_migration_idempotent():
    """Running migrations twice only applies once."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create_table", sql="CREATE TABLE IF NOT EXISTS t1 (id INTEGER);")

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    r1 = runner.run(conn)
    assert len(r1) == 1
    r2 = runner.run(conn)
    assert len(r2) == 0  # Nothing to apply
    conn.close()


# ---------------------------------------------------------------------------
# 3. Data preservation
# ---------------------------------------------------------------------------

def test_migration_preserves_data():
    """Adding a column preserves existing data."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create", sql="CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT);")

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    runner.run(conn)
    conn.execute("INSERT INTO items (id, name) VALUES (1, 'hello')")
    conn.commit()

    # Add migration v2
    runner.add_migration(2, "add_col", sql="ALTER TABLE items ADD COLUMN score REAL DEFAULT 0;")
    runner.run(conn)

    row = conn.execute("SELECT * FROM items WHERE id=1").fetchone()
    assert row["name"] == "hello"
    assert row["score"] == 0.0
    conn.close()


# ---------------------------------------------------------------------------
# 4. Status reporting
# ---------------------------------------------------------------------------

def test_migration_status():
    """get_status returns correct counts."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "v1", sql="CREATE TABLE IF NOT EXISTS s1 (id INTEGER);")
    runner.add_migration(2, "v2", sql="CREATE TABLE IF NOT EXISTS s2 (id INTEGER);")

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row

    status = runner.get_status(conn)
    assert status["pending_count"] == 2
    assert status["applied_count"] == 0

    runner.run(conn)
    status = runner.get_status(conn)
    assert status["pending_count"] == 0
    assert status["applied_count"] == 2
    assert status["latest_version"] == 2
    conn.close()


# ---------------------------------------------------------------------------
# 5. Governance migrations produce correct schema
# ---------------------------------------------------------------------------

def test_governance_migrations():
    """Governance migrations create all expected tables."""
    from mentat.migrations.runner import _governance_migrations
    runner = _governance_migrations()
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    runner.run(conn)

    # Check tables exist
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    table_names = {r["name"] for r in tables if not r["name"].startswith("_")}
    assert "audit_log" in table_names
    assert "model_lineage" in table_names
    assert "promotion_decisions" in table_names
    assert "model_cards" in table_names

    # Check severity column from v2
    cols = conn.execute("PRAGMA table_info(audit_log)").fetchall()
    col_names = {c["name"] for c in cols}
    assert "severity" in col_names
    conn.close()


# ---------------------------------------------------------------------------
# 6. All database runners
# ---------------------------------------------------------------------------

def test_all_runners_apply():
    """All database migration runners apply without error."""
    from mentat.migrations.runner import get_all_runners
    runners = get_all_runners()
    assert len(runners) == 4
    for name, runner in runners.items():
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        results = runner.run(conn)
        assert all(r["status"] == "applied" for r in results), f"{name} migration failed"
        conn.close()
