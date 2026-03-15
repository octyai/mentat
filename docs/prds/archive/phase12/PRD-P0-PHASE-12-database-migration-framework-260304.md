# PRD — Database Migration Framework

**Doc ID:** M-PRD-111
**Priority:** P0
**Phase scope:** Phase 12 — Track B (Deployment)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a MigrationRunner with `_schema_versions` tracking table, versioned forward migrations for all 4 SQLite databases (monitor.db, retraining.db, governance.db, feature_store.db), automatic migration on startup, and rollback safety via pre-migration backups.

---

## Context

Mentat uses 4 SQLite databases that have evolved across phases. Schema changes are currently applied via ad-hoc DDL in application code. This is fragile: schema drift between environments, no version tracking, no rollback path. A migration framework ensures deterministic schema evolution across all environments.

The `src/mentat/migrations/runner.py` module already implements the MigrationRunner with version tracking and the migration registry.

---

## Phase Scope

1. **_schema_versions table:** In each database, create `_schema_versions(version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT)` on first run
2. **MigrationRunner:** Load ordered migration scripts; skip already-applied versions; execute pending migrations in transaction; record version on success
3. **Versioned migrations:** Initial schema migrations for monitor.db (v001), retraining.db (v001), governance.db (v001), feature_store.db (v001)
4. **Startup integration:** Call MigrationRunner.run_all() during FastAPI lifespan startup; fail-fast if any migration errors
5. **Backup safety:** Create .bak copy of database file before applying migrations; log backup path

---

## Non-goals

- No backward/rollback migrations (forward-only; restore from backup)
- No migration CLI tool (programmatic only)
- No support for PostgreSQL or other databases

---

## Interfaces / Contracts

**MigrationRunner API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| run_all | `run_all(db_path: str) -> int` | Apply pending migrations; return count applied |
| get_version | `get_version(db_path: str) -> int` | Current schema version |
| pending | `pending(db_path: str) -> list[Migration]` | List unapplied migrations |

**Migration script format:**

```python
Migration(version=1, name="initial_schema", up="""CREATE TABLE IF NOT EXISTS ...""")
```

---

## Acceptance Criteria

- _schema_versions table created automatically in all 4 databases
- MigrationRunner applies pending migrations in order; skips applied ones
- Schema version advances correctly after each migration
- Pre-migration backup created at {db_path}.bak
- Startup fails with clear error if migration SQL is invalid
- Unit tests: apply v001 to fresh DB; verify tables exist; re-run returns 0 pending
- Integration test: simulate schema drift; verify migration brings DB to latest version

---

## Risks

| Risk | Mitigation |
|------|------------|
| Migration fails mid-transaction, leaves DB in inconsistent state | Each migration runs in transaction; rollback on error |
| Backup files consume disk space | Retention policy: keep last 3 backups per DB |
| Concurrent startup instances run migrations simultaneously | Advisory lock via temp file; only one instance migrates |

---

## Cross-Repo Work Items

- `[repo: mentat]` MigrationRunner in src/mentat/migrations/runner.py
- `[repo: mentat]` Migration scripts for all 4 databases
- `[repo: mentat]` Startup integration in src/mentat/api/lifespan.py
