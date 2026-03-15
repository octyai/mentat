# PRD — Prometheus Metrics Exporter

**Doc ID:** M-PRD-107
**Priority:** P0
**Phase scope:** Phase 12 — Track A (Observability)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a custom Prometheus CollectorRegistry with 12 metric families covering API latency, inference throughput, model governance events, feature store operations, alerting dispatch rates, and system resource usage. Expose a `/metrics` endpoint via PrometheusMiddleware integrated into the FastAPI application.

---

## Context

Phase 11 completed code quality and safety hardening. Phase 12 shifts focus to production observability. Mentat currently lacks structured metrics export; operators rely on log scraping for operational visibility. A Prometheus-compatible `/metrics` endpoint enables Grafana dashboards, alerting rules, and SLA tracking without custom log parsing.

The `src/mentat/api/prometheus.py` module already exists with basic metric definitions. This PRD extends it into a full-featured exporter with 12 metric families and middleware integration.

---

## Phase Scope

1. **Custom CollectorRegistry:** Create a dedicated `mentat_registry` with 12 metric families (Counters, Histograms, Gauges) covering: api_request_duration_seconds, api_request_total, inference_duration_seconds, inference_total, model_promotion_total, governance_event_total, feature_store_retrieval_seconds, feature_store_retrieval_total, alert_dispatch_total, alert_cooldown_active, migration_run_total, system_memory_bytes
2. **PrometheusMiddleware:** ASGI middleware that instruments every request with latency histogram and request counter, labeled by method/path/status
3. **/metrics endpoint:** Register route in app.py that returns `generate_latest(mentat_registry)` with correct content type
4. **Instrumentation hooks:** Add metric.observe() / metric.inc() calls in inference, governance, feature store, and alerting modules

---

## Non-goals

- No Grafana dashboard definitions (separate operational concern)
- No push-gateway support (pull-based only)
- No custom metric types beyond Counter, Histogram, Gauge

---

## Interfaces / Contracts

**Metric families (12):**

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| mentat_api_request_duration_seconds | Histogram | method, path, status | Request latency |
| mentat_api_request_total | Counter | method, path, status | Request count |
| mentat_inference_duration_seconds | Histogram | model_name, version | Inference latency |
| mentat_inference_total | Counter | model_name, version, status | Inference count |
| mentat_model_promotion_total | Counter | model_name, from_stage, to_stage | Promotion events |
| mentat_governance_event_total | Counter | event_type | Governance events |
| mentat_feature_store_retrieval_seconds | Histogram | feature_set | Feature retrieval latency |
| mentat_feature_store_retrieval_total | Counter | feature_set, status | Feature retrieval count |
| mentat_alert_dispatch_total | Counter | channel, severity | Alert dispatches |
| mentat_alert_cooldown_active | Gauge | rule_name | Active cooldowns |
| mentat_migration_run_total | Counter | db_name, status | Migration runs |
| mentat_system_memory_bytes | Gauge | component | Memory usage |

---

## Acceptance Criteria

- `GET /metrics` returns valid Prometheus text format with all 12 metric families
- PrometheusMiddleware records latency and count for every API request
- Inference, governance, feature store, and alerting modules emit metrics
- `prometheus_client` parses output without errors
- Unit tests verify metric increment/observation for each family
- Integration test: make 10 API calls, scrape /metrics, verify counters >= 10

---

## Risks

| Risk | Mitigation |
|------|------------|
| High-cardinality labels (path) cause memory bloat | Normalize paths to route templates; cap label cardinality |
| Metric instrumentation adds latency overhead | Benchmark: <1ms per request for observe() calls |
| Registry conflicts with default prometheus_client registry | Use dedicated CollectorRegistry, not the global default |

---

## Cross-Repo Work Items

- `[repo: mentat]` PrometheusMiddleware and /metrics endpoint in src/mentat/api/
- `[repo: mentat]` Metric instrumentation in inference, governance, feature_store, alerting modules
