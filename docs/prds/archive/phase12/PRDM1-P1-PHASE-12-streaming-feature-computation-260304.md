# PRDM1 — Streaming Feature Computation: Per-Entity Buffers & Streaming Indicators

**PRD:** `PRD-P1-PHASE-12-streaming-feature-computation-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers StreamingFeatureEngine with per-entity circular buffers, streaming indicator adapters (RSI, ATR, Bollinger Band Width), incremental computation, and latency tracking via Prometheus histogram.

---

## Milestone Goal

Compute features incrementally on incoming market data. StreamingFeatureEngine maintains per-entity state with circular buffers, computes RSI/ATR/BBWidth indicators in O(1) per update, and tracks computation latency via Prometheus.

---

## Tasks

- [x] T1: Implement StreamingFeatureEngine central dispatcher
  - Files: `src/mentat/feature_store/streaming.py`
  - Tests: Routes incoming data to correct entity; registers indicator adapters
  - Pass/Fail: Pass

- [x] T2: Implement per-entity circular buffers
  - Files: `src/mentat/feature_store/streaming.py`
  - Tests: Fixed-size ring buffer; O(1) append; correct wrap-around; latest-N retrieval
  - Pass/Fail: Pass

- [x] T3: Implement streaming RSI adapter
  - Files: `src/mentat/feature_store/indicator_adapters.py`
  - Tests: Matches batch RSI within 1e-6 after warmup period
  - Pass/Fail: Pass

- [x] T4: Implement streaming ATR adapter
  - Files: `src/mentat/feature_store/indicator_adapters.py`
  - Tests: Matches batch ATR within 1e-6 after warmup period
  - Pass/Fail: Pass

- [x] T5: Implement streaming Bollinger Band Width adapter
  - Files: `src/mentat/feature_store/indicator_adapters.py`
  - Tests: Matches batch BB Width within 1e-6 after warmup period
  - Pass/Fail: Pass

- [x] T6: Implement latency tracking via Prometheus histogram
  - Files: `src/mentat/feature_store/streaming.py`, `src/mentat/api/prometheus.py`
  - Tests: mentat_feature_computation_seconds histogram records per-update latency
  - Pass/Fail: Pass

- [x] T7: Unit tests for each streaming indicator
  - Files: `tests/test_streaming_features.py`
  - Tests: Compare streaming vs. batch computation; warmup handling; NaN during warmup
  - Pass/Fail: Pass

- [x] T8: Integration test: stream 1000 data points
  - Files: `tests/test_streaming_features.py`
  - Tests: Feature values match batch recomputation; latency within SLA
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: Streaming indicators produce same values as batch equivalents
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: Streaming/batch parity verified within 1e-6
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/feature_store/streaming.py` | StreamingFeatureEngine with per-entity buffers |
| `src/mentat/feature_store/indicator_adapters.py` | Streaming RSI, ATR, Bollinger Band Width adapters |
| `src/mentat/api/prometheus.py` | Feature computation latency histogram |
| `tests/test_streaming_features.py` | Unit and integration tests |
