# PRDM1 — Database Migration Framework: Versioned Schema Evolution

**PRD:** `PRD-P0-PHASE-12-database-migration-framework-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers MigrationRunner implementation with _schema_versions tracking, versioned forward migrations for all 4 SQLite databases (monitor.db, retraining.db, governance.db, feature_store.db), startup integration, and backup safety.

---

## Milestone Goal

Implement deterministic schema evolution for all 4 SQLite databases. MigrationRunner tracks applied versions in _schema_versions table, applies pending migrations in order, creates pre-migration backups, and integrates into FastAPI startup lifecycle.

---

## Tasks

- [x] T1: Implement _schema_versions table creation
  - Files: `src/mentat/migrations/runner.py`
  - Tests: Table created on first run; schema correct (version, name, applied_at)
  - Pass/Fail: Pass

- [x] T2: Implement MigrationRunner.run_all()
  - Files: `src/mentat/migrations/runner.py`
  - Tests: Applies pending migrations in order; skips applied; records version on success
  - Pass/Fail: Pass

- [x] T3: Implement MigrationRunner.get_version() and pending()
  - Files: `src/mentat/migrations/runner.py`
  - Tests: Returns correct current version and list of pending migrations
  - Pass/Fail: Pass

- [x] T4: Create v001 migration for monitor.db
  - Files: `src/mentat/migrations/runner.py`
  - Tests: Initial schema tables created correctly
  - Pass/Fail: Pass

- [x] T5: Create v001 migrations for retraining.db, governance.db, feature_store.db
  - Files: `src/mentat/migrations/runner.py`
  - Tests: All 4 databases have initial schema migrations
  - Pass/Fail: Pass

- [x] T6: Implement pre-migration backup
  - Files: `src/mentat/migrations/runner.py`
  - Tests: .bak file created before migration; backup is valid SQLite database
  - Pass/Fail: Pass

- [x] T7: Integrate MigrationRunner into FastAPI lifespan startup
  - Files: `src/mentat/api/lifespan.py`
  - Tests: Migrations run on startup; fail-fast on error
  - Pass/Fail: Pass

- [x] T8: Unit and integration tests
  - Files: `tests/test_migrations.py`
  - Tests: Fresh DB migration, idempotent re-run, invalid SQL error handling
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/migrations/runner.py` | MigrationRunner with version tracking and migration registry |
| `src/mentat/api/lifespan.py` | Startup integration for automatic migration |
| `tests/test_migrations.py` | Unit and integration tests for migration framework |
