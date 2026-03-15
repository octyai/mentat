# PRD — Feature Serving API

**Doc ID:** M-PRD-120
**Priority:** P2
**Phase scope:** Phase 12 — Track E (Features)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a feature serving API with LRU cache (TTL-based eviction), contract validation against feature store definitions, automatic normalization, serving metrics, and 3 new endpoints for feature retrieval, feature set retrieval, and streaming feature snapshot.

---

## Context

The feature store (M-PRD-118) provides storage and retrieval. The streaming engine (M-PRD-119) computes features in real-time. The feature serving API bridges both, providing a unified HTTP interface for Crank and other consumers to retrieve features with caching, validation, and normalization.

The `src/mentat/feature_store/serving.py` module implements the FeatureServingLayer, and `src/mentat/feature_store/contract.py` provides contract validation. The `src/mentat/feature_store/normalization.py` module handles feature normalization. Cache implementation is in `src/mentat/feature_store/cache.py`.

---

## Phase Scope

1. **LRU cache with TTL:** Cache recent feature retrievals; configurable max_size (default 10000 entries) and TTL (default 60s); evict least-recently-used on capacity; expire stale entries on access
2. **Contract validation:** Validate requested features against feature store definitions; reject requests for deprecated or unknown features; validate dtype compatibility
3. **Normalization:** Apply registered normalization (z-score, min-max, rank) to raw feature values before serving; normalization parameters stored in feature store
4. **Serving metrics:** Track cache hit rate, retrieval latency, validation failures via Prometheus counters/histograms
5. **GET /api/v1/features/{entity_id}:** Retrieve latest features for entity; query params for feature_names, as_of, normalize
6. **GET /api/v1/feature-sets/{set_name}/{entity_id}:** Retrieve all features in a set for entity; point-in-time support
7. **GET /api/v1/features/streaming/{entity_id}:** Retrieve current streaming feature snapshot from StreamingFeatureEngine

---

## Non-goals

- No batch serving API (single entity per request; batch via concurrent requests)
- No feature write API (features written via pipeline, not HTTP)
- No authentication on feature endpoints (covered by existing middleware)

---

## Interfaces / Contracts

**New API endpoints:**

| Endpoint | Method | Parameters | Response |
|----------|--------|-----------|----------|
| /api/v1/features/{entity_id} | GET | feature_names, as_of, normalize | `{"features": {"rsi_14": 0.65, ...}, "timestamp": "..."}` |
| /api/v1/feature-sets/{set_name}/{entity_id} | GET | as_of, normalize | `{"set_name": "...", "features": {...}, "version": 1}` |
| /api/v1/features/streaming/{entity_id} | GET | — | `{"features": {...}, "latency_ms": 2.1, "buffer_size": 500}` |

**Cache configuration:**

| Parameter | Default | Description |
|-----------|---------|-------------|
| max_size | 10000 | Maximum cached entries |
| ttl_seconds | 60 | Time-to-live per entry |
| enabled | true | Cache toggle |

---

## Acceptance Criteria

- LRU cache returns cached features on repeat requests; evicts LRU on capacity
- TTL expires stale entries; subsequent request fetches fresh data
- Contract validation rejects requests for unknown/deprecated features with 400 error
- Normalization correctly applies z-score, min-max, rank transformations
- Serving metrics report cache_hit_total, cache_miss_total, serving_latency_seconds, validation_failure_total
- GET /api/v1/features/{entity_id} returns correct features for entity
- GET /api/v1/feature-sets/{set_name}/{entity_id} returns all features in set
- GET /api/v1/features/streaming/{entity_id} returns current streaming snapshot
- Unit tests for cache (hit/miss/eviction/TTL), contract validation, normalization
- Integration test: store features, serve via API, verify cache behavior and correctness

---

## Risks

| Risk | Mitigation |
|------|------------|
| Cache serves stale features during fast-moving markets | Short TTL (60s default); configurable per-feature; option to bypass cache |
| Normalization parameters drift from training normalization | Store normalization params in feature store; version with feature set |
| High request rate overwhelms feature store DB | Cache absorbs read load; connection pool for DB access |

---

## Cross-Repo Work Items

- `[repo: mentat]` Feature serving layer in src/mentat/feature_store/serving.py
- `[repo: mentat]` Contract validation in src/mentat/feature_store/contract.py
- `[repo: mentat]` Cache implementation in src/mentat/feature_store/cache.py
- `[repo: mentat]` Normalization in src/mentat/feature_store/normalization.py
- `[repo: mentat]` API endpoints in src/mentat/api/app.py
- `[repo: crank]` Consume feature serving API for real-time feature retrieval
