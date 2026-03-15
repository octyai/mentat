# PRDM1 — Feature Serving API: Cache, Validation, Normalization & Endpoints

**PRD:** `PRD-P2-PHASE-12-feature-serving-api-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers feature serving API with LRU cache (TTL-based eviction), contract validation, automatic normalization, serving metrics, and 3 new HTTP endpoints for feature retrieval.

---

## Milestone Goal

Provide a unified HTTP interface for feature retrieval with caching, validation, and normalization. LRU cache with TTL reduces database load. Contract validation ensures only valid features are served. Three new endpoints serve individual features, feature sets, and streaming snapshots.

---

## Tasks

- [x] T1: Implement LRU cache with TTL
  - Files: `src/mentat/feature_store/cache.py`
  - Tests: Cache hit/miss; LRU eviction on capacity; TTL expiration; correct invalidation
  - Pass/Fail: Pass

- [x] T2: Implement contract validation
  - Files: `src/mentat/feature_store/contract.py`
  - Tests: Reject unknown features (400); reject deprecated features; validate dtype
  - Pass/Fail: Pass

- [x] T3: Implement normalization layer
  - Files: `src/mentat/feature_store/normalization.py`
  - Tests: z-score, min-max, rank normalization applied correctly; parameters from feature store
  - Pass/Fail: Pass

- [x] T4: Implement serving metrics (Prometheus)
  - Files: `src/mentat/feature_store/serving.py`, `src/mentat/api/prometheus.py`
  - Tests: cache_hit_total, cache_miss_total, serving_latency_seconds, validation_failure_total tracked
  - Pass/Fail: Pass

- [x] T5: Implement GET /api/v1/features/{entity_id}
  - Files: `src/mentat/api/app.py`, `src/mentat/feature_store/serving.py`
  - Tests: Returns correct features; supports as_of and normalize params
  - Pass/Fail: Pass

- [x] T6: Implement GET /api/v1/feature-sets/{set_name}/{entity_id}
  - Files: `src/mentat/api/app.py`, `src/mentat/feature_store/serving.py`
  - Tests: Returns all features in set; point-in-time support
  - Pass/Fail: Pass

- [x] T7: Implement GET /api/v1/features/streaming/{entity_id}
  - Files: `src/mentat/api/app.py`, `src/mentat/feature_store/serving.py`
  - Tests: Returns current streaming snapshot from StreamingFeatureEngine
  - Pass/Fail: Pass

- [x] T8: Unit and integration tests
  - Files: `tests/test_feature_serving.py`
  - Tests: Cache behavior, contract validation, normalization, endpoint responses
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: 3 new API endpoints for feature serving
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: Contract validation ensures serving matches training features
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/feature_store/serving.py` | FeatureServingLayer with cache integration |
| `src/mentat/feature_store/cache.py` | LRU cache with TTL |
| `src/mentat/feature_store/contract.py` | Feature contract validation |
| `src/mentat/feature_store/normalization.py` | z-score, min-max, rank normalization |
| `src/mentat/api/app.py` | 3 new feature serving endpoints |
| `tests/test_feature_serving.py` | Unit and integration tests |
