"""Tests for database migration framework (M-PRD-111) — PG-only architecture.

Uses MockBackend in place of SqliteBackend for all unit tests.
Migration runners use PG schema constants (no *_SCHEMA_SQLITE variants).
"""

from __future__ import annotations

from typing import Any


# ---------------------------------------------------------------------------
# MockBackend for migration tests
# ---------------------------------------------------------------------------


class _MockBackend:
    """Minimal in-memory backend for migration tests.

    Implements the DatabaseBackend protocol using a dict of 'tables'
    and a simple _schema_versions list.
    """

    def __init__(self):
        self._closed = False
        self._tables: dict[str, list[dict]] = {}
        self._schema_versions_rows: list[dict] = []
        self._arbitrary_store: dict[str, Any] = {}

    # -- Core protocol --

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("backend is closed")
        stripped = sql.strip()

        # _schema_versions INSERT
        if "_schema_versions" in stripped and stripped.upper().startswith("INSERT"):
            version, name, checksum, applied_at, duration_ms = params
            # Enforce PK
            for row in self._schema_versions_rows:
                if row["version"] == version:
                    raise Exception(f"duplicate version {version}")
            self._schema_versions_rows.append({
                "version": version, "name": name, "checksum": checksum,
                "applied_at": applied_at, "duration_ms": duration_ms,
            })
            return 1

        # items INSERT
        if stripped.upper().startswith("INSERT INTO ITEMS"):
            tbl = self._tables.setdefault("items", [])
            tbl.append({"id": params[0], "name": params[1], "score": params[2] if len(params) > 2 else 0.0})
            return 1

        # items UPDATE (add column migration applied)
        if stripped.upper().startswith("UPDATE ITEMS"):
            return 0

        # t1 INSERT
        if stripped.upper().startswith("INSERT INTO T1"):
            tbl = self._tables.setdefault("t1", [])
            row: dict = {"id": params[0]}
            if len(params) > 1:
                row["name"] = params[1]
            tbl.append(row)
            return 1

        return 0

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        total = 0
        for p in params_list:
            total += self.execute(sql, p)
        return total

    def fetch_one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        if self._closed:
            raise RuntimeError("backend is closed")
        stripped = sql.strip().upper()

        # _schema_versions SELECT
        if "_SCHEMA_VERSIONS" in stripped:
            return list(self._schema_versions_rows)

        # sqlite_master equivalent — return empty (no SQLite)
        if "SQLITE_MASTER" in stripped:
            return []

        # items SELECT
        if "FROM ITEMS" in stripped:
            tbl = self._tables.get("items", [])
            if params and "WHERE ID=" in stripped.replace(" ", ""):
                tbl = [r for r in tbl if r.get("id") == params[0]]
            return list(tbl)

        # t1 SELECT
        if "FROM T1" in stripped:
            return list(self._tables.get("t1", []))

        # s1 / s2 SELECT
        if "FROM S1" in stripped:
            return list(self._tables.get("s1", []))
        if "FROM S2" in stripped:
            return list(self._tables.get("s2", []))

        return []

    def execute_script(self, sql: str) -> None:
        if self._closed:
            raise RuntimeError("backend is closed")
        # Parse CREATE TABLE IF NOT EXISTS statements to register tables
        import re
        for match in re.finditer(
            r"CREATE\s+(?:TEMP\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\S+)",
            sql,
            re.IGNORECASE,
        ):
            raw_name = match.group(1).lower().strip('"').strip("'")
            # Strip schema prefix (e.g. timeseries.audit_log -> audit_log)
            table_name = raw_name.split(".")[-1]
            if table_name not in self._tables:
                self._tables[table_name] = []

        # CREATE TABLE _schema_versions specifically
        if "_schema_versions" not in self._tables:
            if "_schema_versions" in sql.lower():
                self._tables["_schema_versions"] = []

    def close(self) -> None:
        self._closed = True

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed


def _make_backend() -> _MockBackend:
    return _MockBackend()


# ---------------------------------------------------------------------------
# 1. Migration lifecycle
# ---------------------------------------------------------------------------


def test_migration_lifecycle():
    """Migrations apply in order and record in _schema_versions."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create_table", sql="CREATE TABLE IF NOT EXISTS t1 (id INTEGER PRIMARY KEY, name TEXT);")
    runner.add_migration(2, "add_column", sql="ALTER TABLE t1 ADD COLUMN value REAL DEFAULT 0;")

    backend = _make_backend()
    results = runner.run(backend)
    assert len(results) == 2
    assert results[0]["version"] == 1
    assert results[0]["status"] == "applied"
    assert results[1]["version"] == 2
    assert results[1]["status"] == "applied"
    backend.close()


# ---------------------------------------------------------------------------
# 2. Idempotency
# ---------------------------------------------------------------------------


def test_migration_idempotent():
    """Running migrations twice only applies once."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create_table", sql="CREATE TABLE IF NOT EXISTS t1 (id INTEGER);")

    backend = _make_backend()
    r1 = runner.run(backend)
    assert len(r1) == 1
    r2 = runner.run(backend)
    assert len(r2) == 0  # Nothing to apply
    backend.close()


# ---------------------------------------------------------------------------
# 3. Data preservation
# ---------------------------------------------------------------------------


def test_migration_preserves_data():
    """Adding a column preserves existing data (verified via fetch_one)."""
    from mentat.migrations.runner import MigrationRunner
    runner = MigrationRunner("test")
    runner.add_migration(1, "create", sql="CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT);")

    backend = _make_backend()
    runner.run(backend)
    backend.execute("INSERT INTO items (id, name) VALUES (%s, %s)", (1, "hello"))

    # Add migration v2
    runner.add_migration(2, "add_col", sql="ALTER TABLE items ADD COLUMN score REAL DEFAULT 0;")
    runner.run(backend)

    row = backend.fetch_one("SELECT * FROM items WHERE id=%s", (1,))
    assert row is not None
    assert row["name"] == "hello"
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

    backend = _make_backend()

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
# 5. Governance migrations produce correct schema names
# ---------------------------------------------------------------------------


def test_governance_migrations():
    """Governance runner uses the PG GOVERNANCE_SCHEMA constant."""
    from mentat.db.schema import GOVERNANCE_SCHEMA
    from mentat.migrations.runner import _governance_migrations

    runner = _governance_migrations()
    assert len(runner._migrations) >= 1
    # The first migration uses GOVERNANCE_SCHEMA
    m = runner._migrations[0]
    assert m.name == "initial_schema"

    # Verify GOVERNANCE_SCHEMA is PG DDL (no SQLite syntax)
    assert "AUTOINCREMENT" not in GOVERNANCE_SCHEMA
    assert "CREATE TABLE" in GOVERNANCE_SCHEMA


# ---------------------------------------------------------------------------
# 6. All database runners registered
# ---------------------------------------------------------------------------


def test_all_runners_registered():
    """get_all_runners returns all 8 expected runners."""
    from mentat.migrations.runner import get_all_runners
    runners = get_all_runners()
    assert len(runners) == 8
    expected = {
        "governance", "execution", "retraining", "monitor",
        "reputation", "feature_store", "portfolio_tracker", "rebalancing",
    }
    assert set(runners.keys()) == expected


def test_all_runners_apply_to_mock():
    """All 8 runners apply without error against MockBackend."""
    from mentat.migrations.runner import get_all_runners
    runners = get_all_runners()
    for name, runner in runners.items():
        backend = _make_backend()
        results = runner.run(backend)
        assert len(results) >= 1, f"{name}: expected at least one migration"
        for r in results:
            assert r["status"] == "applied", f"{name} migration {r['version']} failed: {r}"
        backend.close()


# ---------------------------------------------------------------------------
# 7. Migration schemas use PG schema constants (no *_SCHEMA_SQLITE)
# ---------------------------------------------------------------------------


def test_migration_schemas_are_pg_only():
    """All migration runner schemas reference PG constants, not SQLite ones."""
    import mentat.db.schema as schema_mod

    pg_constants = [
        "EXECUTION_SCHEMA", "GOVERNANCE_SCHEMA", "MONITOR_SCHEMA",
        "REPUTATION_SCHEMA", "FEATURE_STORE_SCHEMA", "RETRAINING_SCHEMA",
        "PORTFOLIO_TRACKER_SCHEMA", "REBALANCING_SCHEMA",
    ]
    for const_name in pg_constants:
        assert hasattr(schema_mod, const_name), f"Missing schema constant: {const_name}"
        ddl = getattr(schema_mod, const_name)
        assert "AUTOINCREMENT" not in ddl, f"{const_name} contains SQLite AUTOINCREMENT"
        assert len(ddl) > 50, f"{const_name} is suspiciously short"


def test_no_sqlite_schema_constants():
    """*_SCHEMA_SQLITE constants must not exist in schema.py."""
    import mentat.db.schema as schema_mod
    sqlite_constants = [
        attr for attr in dir(schema_mod) if attr.endswith("_SCHEMA_SQLITE")
    ]
    assert sqlite_constants == [], (
        f"Found SQLite schema constants that should be removed: {sqlite_constants}"
    )


def test_no_pg_suffixed_schema_constants():
    """*_SCHEMA_PG constants must not exist — single *_SCHEMA form only."""
    import mentat.db.schema as schema_mod
    pg_suffixed = [
        attr for attr in dir(schema_mod)
        if attr.endswith("_SCHEMA_PG") or attr.endswith("_SCHEMA_POSTGRESQL")
    ]
    assert pg_suffixed == [], (
        f"Found _SCHEMA_PG suffixed constants that should be renamed: {pg_suffixed}"
    )
