# PRD — Crank Feature Serving API Consumption

**Doc ID:** M-PRD-131
**Priority:** P2
**Phase scope:** Phase 12 — Track B
**Status:** Stub (pending Crank implementation)
**Owner:** Crank (spec authored by Mentat)
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Add an optional HTTP client in Crank that fetches pre-computed features from Mentat's Feature Serving API (`GET /api/features/latest/{entity_id}`) instead of computing features locally, reducing code duplication and ensuring feature parity between training and inference.

---

## Context

Phase 12 in Mentat introduces a Feature Store (M-PRD-118), Streaming Feature Pipeline (M-PRD-119), and Feature Serving API (M-PRD-120). Together, these provide a centralized, versioned feature computation service:

- **Feature Store (M-PRD-118):** Stores materialized feature vectors keyed by entity (symbol/pair), with versioned schemas and point-in-time lookups.
- **Streaming Pipeline (M-PRD-119):** Continuously ingests market data and computes features in real-time, writing to the store.
- **Serving API (M-PRD-120):** Exposes `GET /api/features/latest/{entity_id}` to retrieve the most recent feature vector for a given entity.

Currently, Crank computes features locally using its own implementation of the feature engineering logic. This creates a risk of training/serving skew: if Mentat updates feature definitions, Crank's local computation may diverge. The Feature Serving API eliminates this risk by letting Crank fetch features directly from Mentat.

This is an **optional** integration. Crank can continue computing features locally as a fallback or for latency-sensitive scenarios.

---

## Dependencies

- **M-PRD-118** (Feature Store) in Mentat — storage layer
- **M-PRD-119** (Streaming Feature Pipeline) in Mentat — real-time computation
- **M-PRD-120** (Feature Serving API) in Mentat — HTTP serving endpoint

---

## Requirements

### Feature Client (`MentatFeatureClient`)

1. **Endpoint:** `GET {mentat_base_url}/api/features/latest/{entity_id}?version={feature_version}`
2. **Entity ID format:** Symbol or trading pair identifier (e.g., `BTCUSDT`, `ETHUSDT`).
3. **Version parameter:** Optional. If provided, requests features matching a specific feature contract version. If omitted, returns the latest available version.
4. **Response caching:** Cache feature vectors locally with a configurable TTL (default: 500ms). Serve from cache if a request for the same entity arrives within the TTL window.
5. **Batch pre-fetch:** Support pre-fetching features for a list of entities on a configurable interval (e.g., every 1 second), so features are warm in cache when the trading loop needs them.

### Integration Mode Configuration

1. **Mode enum:** `FeatureSource::LOCAL` (current behavior, default), `FeatureSource::REMOTE`, `FeatureSource::REMOTE_WITH_LOCAL_FALLBACK`.
2. **LOCAL:** Crank computes features internally. No HTTP calls.
3. **REMOTE:** Crank fetches features from Mentat. If the API is unavailable, inference is skipped for that tick.
4. **REMOTE_WITH_LOCAL_FALLBACK:** Crank fetches from Mentat. If the API is unavailable or latency exceeds threshold, falls back to local computation with a logged warning.

### Configuration

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `feature_source` | `String` | `"local"` | One of `local`, `remote`, `remote_with_local_fallback` |
| `feature_api_url` | `String` | `""` | Base URL of Mentat Feature Serving API |
| `feature_cache_ttl_ms` | `u64` | `500` | TTL for cached feature vectors |
| `feature_prefetch_interval_ms` | `u64` | `1000` | Interval for batch pre-fetch |
| `feature_prefetch_entities` | `Vec<String>` | `[]` | Entities to pre-fetch (e.g., `["BTCUSDT", "ETHUSDT"]`) |
| `feature_request_timeout_ms` | `u64` | `200` | HTTP request timeout for feature fetch |
| `feature_contract_version` | `String` | `""` | Pin to a specific feature contract version |

### Error Handling

- API timeout or network error: log warning, follow mode-specific fallback behavior.
- Version mismatch (requested version not available): log error, fall back to local if configured.
- Malformed response (missing fields, wrong types): log error, reject response, fall back to local if configured.
- Feature schema drift detected (response field count differs from expected): log critical warning, continue with local features.

---

## Non-goals

- No write path from Crank to the Feature Store (Mentat owns all feature computation).
- No streaming/push delivery of features (request-response only; SSE events are separate).
- No replacement of Crank's local feature computation code (kept as fallback).
- No authentication in this stub (see M-PRD-AUTH for future auth header integration).

---

## Interfaces / Contracts

### GET /api/features/latest/{entity_id} (Mentat)

**Request:**
```
GET /api/features/latest/BTCUSDT?version=2.1.0
Accept: application/json
```

**Response:**
```json
{
  "entity_id": "BTCUSDT",
  "feature_version": "2.1.0",
  "computed_at": "2026-03-04T12:34:56.789Z",
  "features": {
    "spread_bps": 1.23,
    "volatility_1m": 0.045,
    "order_imbalance": 0.12,
    "momentum_5m": 0.003,
    "regime_label": 2,
    "kyle_lambda": 0.00015
  },
  "feature_names_ordered": [
    "spread_bps",
    "volatility_1m",
    "order_imbalance",
    "momentum_5m",
    "regime_label",
    "kyle_lambda"
  ]
}
```

### Feature Vector Contract

- `feature_names_ordered` guarantees the order matches the ONNX model's input tensor order.
- `feature_version` must match the version the currently loaded ONNX model was trained on.
- Crank should validate that `feature_names_ordered` length matches the model's expected input dimension.

---

## Acceptance Criteria

- Feature client successfully fetches and parses feature vectors from Mentat API
- Response caching reduces redundant HTTP calls within TTL window
- Batch pre-fetch warms the cache for configured entities
- All three feature source modes (`local`, `remote`, `remote_with_local_fallback`) work correctly
- Fallback to local features works when API is unavailable (in `remote_with_local_fallback` mode)
- Feature version validation rejects mismatched versions with clear error logs
- Request timeout is enforced and does not block the trading loop

---

## Risks

| Risk | Mitigation |
|------|------------|
| Network latency adds to inference critical path | Response caching + batch pre-fetch + low timeout |
| Feature version drift between Mentat and loaded ONNX model | Version parameter in request + validation on response |
| Mentat Feature API downtime impacts Crank trading | `remote_with_local_fallback` mode; local computation always available |
| Increased Mentat API load from Crank polling | Cache TTL reduces call frequency; pre-fetch is batched |

---

## Cross-Repo Work Items

- `[repo: crank]` Implement `MentatFeatureClient` with caching and pre-fetch
- `[repo: crank]` Add `FeatureSource` mode configuration to Crank config
- `[repo: crank]` Wire feature client into inference pipeline as alternative to local computation
- `[repo: mentat]` M-PRD-118 + M-PRD-119 + M-PRD-120 implement Feature Store, Streaming Pipeline, and Serving API
- Depends on: M-PRD-118 (Feature Store), M-PRD-119 (Streaming Pipeline), M-PRD-120 (Feature Serving API)
