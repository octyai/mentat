# PRD — Streaming Feature Computation

**Doc ID:** M-PRD-119
**Priority:** P1
**Phase scope:** Phase 12 — Track E (Features)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a StreamingFeatureEngine with per-entity circular buffers, streaming indicator adapters (RSI, ATR, Bollinger Band Width), incremental computation on each new data point, and latency tracking for feature computation pipeline.

---

## Context

The feature store (M-PRD-118) handles batch feature storage and retrieval. Production trading requires real-time feature computation on incoming market data. A streaming feature engine maintains per-entity state and computes features incrementally without re-processing historical data.

The `src/mentat/feature_store/streaming.py` module implements the StreamingFeatureEngine, and `src/mentat/feature_store/indicator_adapters.py` provides the streaming indicator implementations.

---

## Phase Scope

1. **StreamingFeatureEngine:** Central engine managing per-entity feature computation; registers indicator adapters; routes incoming data to correct entity buffer
2. **Per-entity circular buffers:** Fixed-size ring buffers per entity (default 1000 elements); O(1) append; O(1) latest-N retrieval
3. **Streaming RSI:** Incremental RSI computation using Wilder's smoothing; maintains running average gain/loss per entity
4. **Streaming ATR:** Incremental Average True Range using EMA; maintains running ATR per entity
5. **Streaming Bollinger Band Width:** Incremental BB width using online mean/variance; maintains running statistics per entity
6. **Latency tracking:** Measure and log feature computation latency per update; expose as Prometheus histogram (mentat_feature_computation_seconds)

---

## Non-goals

- No persistence of streaming state (in-memory only; restart recomputes from recent history)
- No custom indicator DSL (hardcoded adapters for Phase 12)
- No multi-entity aggregation features (per-entity only)

---

## Interfaces / Contracts

**StreamingFeatureEngine API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| register_indicator | `register_indicator(name, adapter) -> None` | Register streaming indicator |
| update | `update(entity_id, timestamp, ohlcv) -> dict[str, float]` | Process new data point; return computed features |
| get_state | `get_state(entity_id) -> EntityState` | Get current buffer and indicator state |
| reset | `reset(entity_id) -> None` | Clear entity state |

**Streaming indicator interface:**

```python
class StreamingIndicator(Protocol):
    def update(self, value: float) -> float: ...
    def reset(self) -> None: ...
```

---

## Acceptance Criteria

- StreamingFeatureEngine routes data to correct entity and computes features incrementally
- Circular buffer correctly wraps and provides latest-N values
- Streaming RSI matches batch RSI computation within 1e-6 after warmup period
- Streaming ATR matches batch ATR computation within 1e-6 after warmup period
- Streaming BB Width matches batch BB Width computation within 1e-6 after warmup period
- Latency tracking reports feature computation time via Prometheus histogram
- Unit tests for each streaming indicator with comparison to batch computation
- Integration test: stream 1000 data points, verify feature values match batch recomputation

---

## Risks

| Risk | Mitigation |
|------|------------|
| Floating-point drift in incremental computation | Periodic full recomputation every N updates; compare and correct |
| Memory grows unbounded with many entities | Fixed buffer size; evict least-recently-updated entities above threshold |
| Indicator warmup period produces incorrect early values | Return NaN during warmup; document warmup length per indicator |

---

## Cross-Repo Work Items

- `[repo: mentat]` Streaming feature engine in src/mentat/feature_store/streaming.py
- `[repo: mentat]` Indicator adapters in src/mentat/feature_store/indicator_adapters.py
- `[repo: mentat]` Prometheus latency metric in src/mentat/api/prometheus.py
