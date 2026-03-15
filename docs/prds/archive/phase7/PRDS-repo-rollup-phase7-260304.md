# PRDS — Phase 7 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 7 adds real-time event streaming (Track B) and model governance (Track D) to Mentat, plus cross-repo contract documentation (Track E). 10 PRDs, 6 new source modules, 9 modified modules, 11 new API endpoints, 108 new tests, 0 regressions.

**Test suite:** 1010 total (up from 902 pre-Phase 7), all passing.

---

## Completed phases (cumulative)

| Phase | Scope | Status |
|-------|-------|--------|
| Phase 1 | Research Application: data/schema, features, labeling, training, backtesting, ONNX export | Done |
| Phase 1.5 | Polish & Crank parity: latency snapshots, validate-export, slippage, parity script | Done |
| Future v1 | Parity testing guide, regressor support, configurable feature list | Done |
| Future v2 / Backlog | Data ingestion, feature engineering, training/validation, backtesting, export/artifacts, APIs, DX | Done |
| Next steps | Drift API, metrics endpoint | Done |
| Phase 2 prep | API contract, ML service surface, artifacts | Done |
| Phase 2 support | Model CRUD, OpenAPI, pagination, upload limits, discovery, integration docs, env, dotenv | Done |
| Phase 2 bundles | 7 P0 bundle PRDs: artifact registry, regime analytics, ruin simulator, convexity, feature importance, vol transition, cross-venue eval | Done |
| Phase 2 inference | Strategy inference (P0): hypothesis engine, rule induction, walk-forward CV, artifact builder | Done |
| Phase 2 polymarket | Polymarket probability modeling (P1): fair value, edge, leader classification, config recommendations | Done |
| Phase 3a | Multi-leader portfolio + live drift monitor: correlation matrix, portfolio optimization, SQLite monitoring, 4 drift detectors, alert system, 6 API endpoints | Done |
| Phase 3b/3c | Strategy artifact consumption, cross-platform venue adapters, ML meta-models for leader classification | Done |
| Phase 4 | Model A/B testing, Kalshi integration, live execution feedback loop | Done |
| Phase 5c/5d | Vol regime forecasting API, inference job API, ruin analysis API, microstructure analysis completion | Done |
| Phase 6 | Production hardening, automation layer, advanced analytics — 12 PRDs, 187 tests | Done |
| Phase 7 | Real-time streaming, model governance, cross-repo contracts — 10 PRDs, 108 tests | Done |

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Milestones + status

| Milestone | PRD | Track | Tests | Status |
|-----------|-----|-------|-------|--------|
| In-Process Event Bus | M-PRD-056 | B (P0) | 17 | Complete |
| SSE Streaming Endpoint | M-PRD-057 | B (P0) | 15 | Complete |
| Event Instrumentation | M-PRD-058 | B (P1) | 12 | Complete |
| Governance Database | M-PRD-059 | D (P0) | 16 | Complete |
| Governance Service | M-PRD-060 | D (P0) | 12 | Complete |
| Governance API | M-PRD-061 | D (P1) | 14 | Complete |
| Promoter Persistence Migration | M-PRD-062 | D (P1) | 7 | Complete |
| Pipeline Lineage Integration | M-PRD-063 | D (P1) | 8 | Complete |
| Governance Event Bridge | M-PRD-064 | D (P2) | 9 | Complete |
| Cross-Repo PRD (docs only) | M-PRD-065 | E (P2) | 0 | Complete |

Phase 7 total: 10 PRDs, 108 tests, 0 regressions.

---

## Completed tasks summary

### Track B: Real-Time Streaming & Event Architecture

#### M-PRD-056 — In-Process Event Bus

- [x] `src/mentat/api/event_bus.py` — `EventType` enum (15 types), `Event` dataclass, `EventBus` with ring buffer (`deque(maxlen=5000)`), `EventSubscription` with `Queue(maxsize=1000)`, per-subscriber filtering, singleton accessor
- [x] `tests/test_event_bus.py` — 17 tests (publish/subscribe, filtering, overflow, concurrency, cleanup, correlation ID, history replay)

#### M-PRD-057 — SSE Streaming Endpoint

- [x] `src/mentat/api/sse.py` — `sse_format()`, `_parse_filter_types()`, `_event_stream()` async generator with keepalive, `create_stream_response()`
- [x] `src/mentat/api/app.py` — 3 new endpoints: `GET /api/events/stream`, `GET /api/events/history`, `GET /api/events/types`; 3 discovery links added
- [x] `tests/test_sse.py` — 15 tests

#### M-PRD-058 — Event Instrumentation

- [x] 7 modules instrumented with `_try_emit()` pattern (try/except, no-op when bus is None):
  - `execution/db.py` — `trade.ingested`, `trade.settled`
  - `execution/drift_detector.py` — `drift.alert`
  - `execution/retraining.py` — `retrain.requested`, `retrain.approved`
  - `execution/retrain_executor.py` — `retrain.stage_changed`, `retrain.completed`, `retrain.failed`
  - `execution/promoter.py` — `promotion.decided`, `promotion.rolled_back`
  - `api/scheduler.py` — `scheduler.job_completed`, `scheduler.job_failed`
  - `execution/snapshot_aggregator.py` — `snapshot.aggregated`
- [x] `tests/test_event_instrumentation.py` — 12 tests

### Track D: Model Governance & Audit

#### M-PRD-059 — Governance Database

- [x] `src/mentat/governance/__init__.py` — package init
- [x] `src/mentat/governance/db.py` — SQLite with 4 tables (`audit_log`, `model_lineage`, `promotion_decisions`, `model_cards`), WAL mode, `ConnectionPool`, thread-safe via `threading.Lock`
- [x] `tests/test_governance_db.py` — 16 tests

#### M-PRD-060 — Governance Service

- [x] `src/mentat/governance/service.py` — `GovernanceService` facade with `log_event()`, `query_audit_log()`, `record_lineage()`, `get_lineage_chain()`, `get_lineage_graph()`, `persist_decision()`, `upsert_model_card()`, singleton accessor
- [x] `tests/test_governance_service.py` — 12 tests

#### M-PRD-061 — Governance API

- [x] `src/mentat/api/app.py` — 8 new endpoints:
  - `GET /api/governance/audit-log`
  - `GET /api/governance/lineage/{model_id}`
  - `GET /api/governance/lineage/{model_id}/graph`
  - `GET /api/governance/model-cards` (list)
  - `GET /api/governance/model-cards/{model_id}` (detail)
  - `POST /api/governance/model-cards/{model_id}` (upsert)
  - `GET /api/governance/promotion-decisions` (list)
  - `GET /api/governance/promotion-decisions/{decision_id}` (detail)
- [x] `tests/test_governance_api.py` — 14 tests

#### M-PRD-062 — Promoter Persistence Migration

- [x] `src/mentat/execution/promoter.py` — accepts `governance` parameter, loads from governance DB on init, write-behind `_persist_decision()`, rollback persistence
- [x] `tests/test_promoter_persistence.py` — 7 tests

#### M-PRD-063 — Pipeline Lineage Integration

- [x] `src/mentat/pipeline/run.py` — records lineage (dataset/feature/config hashes) and upserts model card at end of `run_pipeline()`
- [x] `src/mentat/export/bundle.py` — `include_lineage=True` writes `{model_name}_lineage.json` into bundle
- [x] `tests/test_pipeline_lineage.py` — 8 tests

#### M-PRD-064 — Governance Event Bridge

- [x] `src/mentat/governance/event_bridge.py` — `GovernanceEventBridge` with `EVENT_AUDIT_MAP`, background daemon thread draining subscription queue to audit log
- [x] `tests/test_governance_event_bridge.py` — 9 tests

### Track E: Cross-Repo Debt

#### M-PRD-065 — Cross-Repo PRD (Documentation Only)

- [x] `docs/prds/PRD-P2-PHASE-7-cross-repo-streaming-governance-260304.md` — SSE contract, governance API contract, Crank SSE subscription spec, 12 carried-forward items

---

## New source modules (6)

| # | Module | PRD |
|---|--------|-----|
| 1 | `src/mentat/api/event_bus.py` | M-PRD-056 |
| 2 | `src/mentat/api/sse.py` | M-PRD-057 |
| 3 | `src/mentat/governance/__init__.py` | M-PRD-059 |
| 4 | `src/mentat/governance/db.py` | M-PRD-059 |
| 5 | `src/mentat/governance/service.py` | M-PRD-060 |
| 6 | `src/mentat/governance/event_bridge.py` | M-PRD-064 |

---

## Modified source modules (9)

| Module | PRDs |
|--------|------|
| `src/mentat/api/app.py` | 057, 061 |
| `src/mentat/execution/promoter.py` | 058, 062 |
| `src/mentat/execution/retrain_executor.py` | 058 |
| `src/mentat/execution/db.py` | 058 |
| `src/mentat/execution/retraining.py` | 058 |
| `src/mentat/execution/drift_detector.py` | 058 |
| `src/mentat/execution/snapshot_aggregator.py` | 058 |
| `src/mentat/api/scheduler.py` | 058 |
| `src/mentat/pipeline/run.py` | 063 |
| `src/mentat/export/bundle.py` | 063 |

---

## New API endpoints (11)

| Method | Path | PRD |
|--------|------|-----|
| GET | `/api/events/stream` | M-PRD-057 |
| GET | `/api/events/history` | M-PRD-057 |
| GET | `/api/events/types` | M-PRD-057 |
| GET | `/api/governance/audit-log` | M-PRD-061 |
| GET | `/api/governance/lineage/{model_id}` | M-PRD-061 |
| GET | `/api/governance/lineage/{model_id}/graph` | M-PRD-061 |
| GET | `/api/governance/model-cards` | M-PRD-061 |
| GET | `/api/governance/model-cards/{model_id}` | M-PRD-061 |
| POST | `/api/governance/model-cards/{model_id}` | M-PRD-061 |
| GET | `/api/governance/promotion-decisions` | M-PRD-061 |
| GET | `/api/governance/promotion-decisions/{decision_id}` | M-PRD-061 |

---

## Test summary

| PRD | Test module | Tests |
|-----|-------------|-------|
| M-PRD-056 | `tests/test_event_bus.py` | 17 |
| M-PRD-057 | `tests/test_sse.py` | 15 |
| M-PRD-058 | `tests/test_event_instrumentation.py` | 12 |
| M-PRD-059 | `tests/test_governance_db.py` | 16 |
| M-PRD-060 | `tests/test_governance_service.py` | 12 |
| M-PRD-061 | `tests/test_governance_api.py` | 14 |
| M-PRD-062 | `tests/test_promoter_persistence.py` | 7 |
| M-PRD-063 | `tests/test_pipeline_lineage.py` | 8 |
| M-PRD-064 | `tests/test_governance_event_bridge.py` | 9 |
| M-PRD-065 | (docs only) | 0 |
| **Total** | | **110** |

Pre-Phase 7 baseline: 902 tests. Post-Phase 7: 1010 tests. Regressions: 0.

---

## Dependency graph (as executed)

```
Wave 1 (parallel):  056 Event Bus
                    059 Governance DB

Wave 2 (parallel):  057 SSE Endpoint              [depends on 056]
                    060 Governance Service          [depends on 059]

Wave 3 (parallel):  058 Event Instrumentation      [depends on 056]
                    061 Governance API              [depends on 060]
                    062 Promoter Persistence        [depends on 060]

Wave 4 (parallel):  063 Pipeline Lineage           [depends on 060]
                    064 Event Bridge               [depends on 056 + 060]
                    065 Cross-Repo PRD             [depends on 057 + 061, docs only]
```

---

## Architectural decisions

1. **In-process event bus (not Redis/Kafka)** — single-process deployment, no horizontal scaling requirement. Events are ephemeral; the audit log (Track D) provides persistence via the event bridge.
2. **SSE (not WebSocket)** — unidirectional server-to-client matches the use case. Auto-reconnect via browser `EventSource` API. No bidirectional messaging needed.
3. **Separate `governance.db` (not extending ExecutionDB)** — different access patterns (append-only audit vs CRUD), avoids schema migration risk, independent backup/archival.
4. **Dual-path promotion persistence** — in-memory list for API speed + GovernanceDB for crash persistence. On restart, load from DB.
5. **Event bridge as background thread** — keeps emission lightweight (queue put only), centralizes audit write logic, decouples bus from persistence.
6. **`_try_emit()` pattern** — all event emissions wrapped in try/except, no-op when bus is None. Existing behavior unchanged without event bus initialization.

---

## Remaining tasks / blockers

- None — Phase 7 fully complete.

---

## Cross-repo work items

### Crank (5 items + SSE subscription)

From `docs/prds/PRD-P2-PHASE-7-cross-repo-streaming-governance-260304.md`:

- `[repo: crank]` Kelly criterion wiring — consume `kelly_fraction` from `POST /api/kelly/sizing`
- `[repo: crank]` CVaR gating — consume tail risk from `POST /api/tail-risk/cvar` for position limits
- `[repo: crank]` Execution algorithm selection — consume optimal split from `POST /api/exec-algos/optimal-split`
- `[repo: crank]` Promotion hot-swap — subscribe to SSE `promotion.decided`, swap ONNX artifact
- `[repo: crank]` Retraining proxy — trigger `POST /api/retraining/requests` when Crank detects local drift
- `[repo: crank]` SSE subscription module in `mentat_client.rs` — drift alert gating, promotion hot-swap

### Crank-Control (10 UI pages)

- `[repo: crank-control]` Audit log viewer — `GET /api/governance/audit-log`
- `[repo: crank-control]` Lineage visualization (DAG) — `GET /api/governance/lineage/{model_id}/graph`
- `[repo: crank-control]` Model card browser — `GET /api/governance/model-cards`
- `[repo: crank-control]` Execution metrics dashboard — `GET /api/execution/metrics/{model_id}`
- `[repo: crank-control]` Retraining request management — `POST /api/retraining/requests` + approve/reject
- `[repo: crank-control]` Promotion decision history — `GET /api/promotion/history`
- `[repo: crank-control]` Strategy drift visualization — `POST /api/strategy-drift/check`
- `[repo: crank-control]` Kelly sizing calculator — `POST /api/kelly/sizing`
- `[repo: crank-control]` Tail risk analyzer — `POST /api/tail-risk/analyze`
- `[repo: crank-control]` Execution algorithm comparison — `POST /api/exec-algos/compare`
