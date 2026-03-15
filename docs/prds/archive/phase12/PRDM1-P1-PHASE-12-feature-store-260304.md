# PRDM1 — Feature Store: SQLite-Backed Feature Registry & Point-in-Time Retrieval

**PRD:** `PRD-P1-PHASE-12-feature-store-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers SQLite-backed feature store with feature definitions, versioned values, feature sets, lineage tracking, point-in-time retrieval, and registry CRUD operations.

---

## Milestone Goal

Centralize feature management in a SQLite-backed feature store. Feature definitions, versioned values, and feature sets with lineage tracking. Point-in-time retrieval prevents look-ahead bias in backtesting. Registry CRUD enables feature lifecycle management.

---

## Tasks

- [x] T1: Implement feature definitions schema and storage
  - Files: `src/mentat/feature_store/db.py`, `src/mentat/feature_store/registry.py`
  - Tests: Feature metadata stored and retrieved correctly; version tracking
  - Pass/Fail: Pass

- [x] T2: Implement feature values storage with time indexing
  - Files: `src/mentat/feature_store/db.py`
  - Tests: Bulk insert and retrieval; correct indexing on (entity_id, feature_name, timestamp)
  - Pass/Fail: Pass

- [x] T3: Implement feature sets (named groups)
  - Files: `src/mentat/feature_store/registry.py`
  - Tests: Feature sets created, versioned, and immutable once published
  - Pass/Fail: Pass

- [x] T4: Implement lineage tracking
  - Files: `src/mentat/feature_store/lineage.py`
  - Tests: Pipeline, parameters, and data sources recorded per computation; queryable
  - Pass/Fail: Pass

- [x] T5: Implement point-in-time retrieval
  - Files: `src/mentat/feature_store/retrieval.py`
  - Tests: Correct as-of retrieval (latest value <= timestamp); handles gaps and duplicates
  - Pass/Fail: Pass

- [x] T6: Implement registry CRUD operations
  - Files: `src/mentat/feature_store/registry.py`
  - Tests: Create, read, list, deprecate operations; deprecation prevents new writes
  - Pass/Fail: Pass

- [x] T7: Unit tests for all operations
  - Files: `tests/test_feature_store.py`
  - Tests: CRUD, point-in-time edge cases, lineage queries, set operations
  - Pass/Fail: Pass

- [x] T8: Integration test with backtest pipeline
  - Files: `tests/test_feature_store.py`
  - Tests: Compute features, store, retrieve for backtest; no data leakage verified
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: Feature values stored in feature_store.db
- [x] feature contract changes: Feature definitions formalized in registry
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: Point-in-time retrieval validated against batch computation
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/feature_store/db.py` | SQLite schema and connection management |
| `src/mentat/feature_store/registry.py` | Feature definitions and sets CRUD |
| `src/mentat/feature_store/retrieval.py` | Point-in-time feature retrieval |
| `src/mentat/feature_store/lineage.py` | Lineage tracking |
| `tests/test_feature_store.py` | Unit and integration tests |
