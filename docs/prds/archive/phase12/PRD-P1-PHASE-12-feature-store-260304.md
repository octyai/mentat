# PRD — Feature Store

**Doc ID:** M-PRD-118
**Priority:** P1
**Phase scope:** Phase 12 — Track E (Features)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a SQLite-backed feature store with feature definitions, versioned feature values, feature sets, lineage tracking, point-in-time retrieval, and registry CRUD operations for managing the feature lifecycle.

---

## Context

Features are currently computed ad-hoc in pipeline code and passed directly to training/inference. This creates duplication, inconsistency between training and serving, and no audit trail for feature values. A feature store centralizes feature definitions, stores computed values with timestamps, and provides point-in-time retrieval to prevent look-ahead bias in backtesting.

The `src/mentat/feature_store/` module implements the full feature store with `db.py`, `registry.py`, `retrieval.py`, `lineage.py`, `contract.py`, `normalization.py`, `cache.py`, and `serving.py`.

---

## Phase Scope

1. **Feature definitions:** Schema for feature metadata (name, dtype, description, source, version, created_at); stored in feature_store.db
2. **Feature values:** Time-indexed feature values (entity_id, feature_name, timestamp, value); efficient bulk insert and retrieval
3. **Feature sets:** Named groups of features used together (e.g., "trading_features_v2"); versioned and immutable once published
4. **Lineage tracking:** Record which pipeline, parameters, and data sources produced each feature value; queryable lineage graph
5. **Point-in-time retrieval:** Given entity_id and timestamp, retrieve feature values as-of that timestamp (no future data); critical for backtest correctness
6. **Registry CRUD:** Create, read, update, deprecate feature definitions; list features by source, version, or set membership

---

## Non-goals

- No real-time feature computation (batch storage only; streaming in M-PRD-119)
- No feature monitoring or drift detection (covered by online learning M-PRD-114)
- No cross-entity feature joins (single entity retrieval only)

---

## Interfaces / Contracts

**FeatureRegistry API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| register | `register(name, dtype, description, source) -> FeatureDefinition` | Create feature definition |
| get | `get(name, version) -> FeatureDefinition` | Retrieve definition |
| list_features | `list_features(source, set_name) -> list[FeatureDefinition]` | List features |
| deprecate | `deprecate(name, version) -> None` | Mark feature as deprecated |

**FeatureRetrieval API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| store | `store(entity_id, feature_name, timestamp, value) -> None` | Store feature value |
| retrieve | `retrieve(entity_id, feature_names, as_of) -> dict[str, float]` | Point-in-time retrieval |
| bulk_retrieve | `bulk_retrieve(entity_ids, feature_set, as_of) -> DataFrame` | Bulk point-in-time retrieval |

---

## Acceptance Criteria

- Feature definitions stored and retrieved from feature_store.db
- Feature values indexed by (entity_id, feature_name, timestamp); efficient range queries
- Feature sets group features; immutable once published
- Lineage records pipeline and parameters for each feature computation
- Point-in-time retrieval returns correct values with no look-ahead bias
- Registry CRUD operations work correctly; deprecation prevents new writes
- Unit tests for all CRUD operations, point-in-time retrieval edge cases (exact timestamp, between timestamps, before first value)
- Integration test: compute features via pipeline, store in feature store, retrieve for backtest, verify no data leakage

---

## Risks

| Risk | Mitigation |
|------|------------|
| SQLite performance degrades with large feature tables | Partition by entity_id; create indexes on (entity_id, feature_name, timestamp) |
| Point-in-time retrieval has edge cases (gaps, duplicates) | Use "latest value <= as_of" semantics; handle nulls explicitly |
| Feature versioning creates storage bloat | Retention policy: keep last 5 versions per feature; archive older |

---

## Cross-Repo Work Items

- `[repo: mentat]` Feature store in src/mentat/feature_store/ (db.py, registry.py, retrieval.py, lineage.py)
- `[repo: mentat]` Feature store migration in src/mentat/migrations/
