# PRDM1 — Prometheus Metrics Exporter: CollectorRegistry & /metrics Endpoint

**PRD:** `PRD-P0-PHASE-12-prometheus-metrics-exporter-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers custom CollectorRegistry with 12 metric families, PrometheusMiddleware for request instrumentation, /metrics endpoint, and metric emission hooks across inference, governance, feature store, and alerting modules.

---

## Milestone Goal

Expose production-grade Prometheus metrics from Mentat API. Custom CollectorRegistry with 12 metric families covering API latency, inference throughput, governance events, feature store operations, alerting dispatches, and system resources. /metrics endpoint returns valid Prometheus text format.

---

## Tasks

- [x] T1: Create custom mentat_registry CollectorRegistry
  - Files: `src/mentat/api/prometheus.py`
  - Tests: Registry created with no default metrics; isolated from global registry
  - Pass/Fail: Pass

- [x] T2: Define 12 metric families (Counter, Histogram, Gauge)
  - Files: `src/mentat/api/prometheus.py`
  - Tests: All 12 metrics registered; correct types and labels
  - Pass/Fail: Pass

- [x] T3: Implement PrometheusMiddleware (ASGI)
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/api/middleware.py`
  - Tests: Middleware records request duration and count for every request
  - Pass/Fail: Pass

- [x] T4: Register /metrics endpoint in app.py
  - Files: `src/mentat/api/app.py`
  - Tests: GET /metrics returns valid Prometheus text format
  - Pass/Fail: Pass

- [x] T5: Add metric hooks in inference module
  - Files: `src/mentat/inference/`
  - Tests: Inference duration and count metrics emitted on each inference call
  - Pass/Fail: Pass

- [x] T6: Add metric hooks in governance and alerting modules
  - Files: `src/mentat/governance/`, `src/mentat/alerting/`
  - Tests: Governance events and alert dispatches tracked
  - Pass/Fail: Pass

- [x] T7: Add metric hooks in feature store module
  - Files: `src/mentat/feature_store/`
  - Tests: Feature retrieval duration and count metrics emitted
  - Pass/Fail: Pass

- [x] T8: Unit and integration tests for all metrics
  - Files: `tests/test_prometheus_metrics.py`
  - Tests: Verify all 12 metric families emit correct values; integration test scrapes /metrics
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
| `src/mentat/api/prometheus.py` | Custom CollectorRegistry, 12 metric families, PrometheusMiddleware |
| `src/mentat/api/app.py` | /metrics endpoint registration |
| `src/mentat/api/middleware.py` | Middleware integration |
| `tests/test_prometheus_metrics.py` | Unit and integration tests for metrics |
