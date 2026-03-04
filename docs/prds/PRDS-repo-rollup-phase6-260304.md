# PRDS — Phase 6 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 6 closes production-readiness gaps across three tracks: Production Hardening (Track A), Automation Layer (Track B), and Advanced Analytics (Track C). 12 PRDs, 23 milestones, ~120 tasks, 187 new tests, 0 regressions.

**Test suite:** 902 total (up from 715 pre-Phase 5 / 775 pre-Phase 6), all passing.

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
| Phase 6 | Production hardening, automation layer, advanced analytics | Done |

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Milestones + status

| Milestone | PRD | Track | Tests | Status |
|-----------|-----|-------|-------|--------|
| PRDM1 — Thread-Safe Job Stores with Async I/O | M-PRD-044 | A (P0) | 18 | Complete |
| PRDM1 — Database Hardening: WAL, Connection Pool, Graceful Shutdown | M-PRD-045 | A (P0) | 16 | Complete |
| PRDM1 — Data Retention Policies | M-PRD-046 | A (P0) | 14 | Complete |
| PRDM1 — Structured Logging with Correlation IDs | M-PRD-047 | A (P0) | 12 | Complete |
| PRDM1 — Background Drift Monitor Scheduler | M-PRD-048 | B (P0) | 14 | Complete |
| PRDM1 — Auto-Execute Approved Retraining Pipeline | M-PRD-049 | B (P1) | 16 | Complete |
| PRDM1 — Model Promotion Pipeline | M-PRD-050 | B (P1) | 17 | Complete |
| PRDM1 — Periodic Performance Snapshot Aggregation | M-PRD-051 | B (P1) | 14 | Complete |
| PRDM1 — Kelly Criterion Position Sizing API | M-PRD-052 | C (P1) | 14 | Complete |
| PRDM1 — Tail Risk and CVaR Analytics | M-PRD-053 | C (P2) | 16 | Complete |
| PRDM1 — Strategy Drift Detection | M-PRD-054 | C (P2) | 14 | Complete |
| PRDM1 — Execution Algorithm Optimization | M-PRD-055 | C (P2) | 16 | Complete |

Phase 6 total: 12 PRDs, 23 milestones, ~120 tasks, 187 tests, 0 regressions.

---

## Completed tasks summary

### Track A: Production Hardening (P0)

#### M-PRD-044 — Thread-Safe Job Stores with Async I/O

- [x] `src/mentat/api/job_store.py` — Generic `JobStore` class with `threading.Lock`, atomic JSON persistence, capacity eviction, `purge_older_than()`
- [x] `api/app.py` — Migrated all 4 duplicated in-memory job stores (backtest, parameter_search, inference, ruin) to `JobStore` instances, removing ~200 lines of duplicated globals and helpers
- [x] `tests/test_job_store.py` — 18 tests (thread safety, persistence round-trip, concurrent access)

#### M-PRD-045 — Database Hardening: WAL, Connection Pool, Graceful Shutdown

- [x] `src/mentat/execution/pool.py` — `ConnectionPool` with WAL mode, `check_same_thread=False`, busy timeout
- [x] `src/mentat/api/lifespan.py` — FastAPI lifespan context manager with `register_shutdown()`
- [x] `execution/db.py` — WAL + pool support (modified)
- [x] `execution/retraining.py` — WAL integration (modified)
- [x] `api/app.py` — lifespan integration (modified)
- [x] `tests/test_db_pool.py` — 16 tests

#### M-PRD-046 — Data Retention Policies

- [x] `src/mentat/api/retention.py` — `RetentionManager` with 7 configurable policies, env var TTL, `purge_all()`
- [x] Endpoints: `GET /api/retention/policies`, `PUT /api/retention/policies/{name}`, `POST /api/retention/purge`, `GET /api/retention/history`
- [x] `tests/test_retention.py` — 14 tests

#### M-PRD-047 — Structured Logging with Correlation IDs

- [x] `src/mentat/api/middleware.py` — `CorrelationIdMiddleware`, context vars for `request_id`/`job_id`/`model_id`
- [x] `log_config.py` — `StructuredFormatter` with context binding, `HumanFormatter`, dynamic `set_log_level()` (modified)
- [x] `tests/test_structured_logging.py` — 12 tests

### Track B: Automation Layer (P0–P1)

#### M-PRD-048 — Background Drift Monitor Scheduler

- [x] `src/mentat/api/scheduler.py` — `MentatScheduler` using `threading.Thread`/`Event`, `create_default_scheduler()` with 4 jobs (leader drift, execution drift, retention purge, retrain poll), all wired to real implementations
- [x] Endpoints: `GET /api/scheduler/status`, `POST /api/scheduler/start`, `POST /api/scheduler/stop`, `POST /api/scheduler/jobs/{id}/trigger`, `PUT /api/scheduler/jobs/{id}`
- [x] `tests/test_scheduler.py` — 14 tests

#### M-PRD-049 — Auto-Execute Approved Retraining Pipeline

- [x] `src/mentat/execution/retrain_executor.py` — `RetrainExecutor` with 6-stage pipeline (preparing → training → backtesting → validating → exporting → completed), `ValidationThresholds`, rate limiting, `poll_and_execute()`
- [x] `tests/test_retrain_executor.py` — 16 tests

#### M-PRD-050 — Model Promotion Pipeline

- [x] `src/mentat/execution/promoter.py` — `ModelPromoter` with evaluate/rollback, `MENTAT_AUTO_PROMOTE` env toggle, audit trail
- [x] Endpoints: `POST /api/promotion/evaluate`, `POST /api/promotion/rollback/{id}`, `GET /api/promotion/history`, `GET /api/promotion/decisions/{id}`
- [x] `tests/test_promoter.py` — 17 tests

#### M-PRD-051 — Periodic Performance Snapshot Aggregation

- [x] `src/mentat/execution/snapshot_aggregator.py` — `SnapshotAggregator` with rolling stats (7d/30d/90d), snapshot diffing, drift severity classification
- [x] Endpoints: `POST /api/snapshots/aggregate/{model_id}`, `GET /api/snapshots/summary/{model_id}`, `GET /api/snapshots/timeline/{model_id}`, `GET /api/snapshots/history`
- [x] `tests/test_snapshot_aggregator.py` — 14 tests

### Track C: Advanced Analytics (P1–P2)

#### M-PRD-052 — Kelly Criterion Position Sizing API

- [x] `src/mentat/analytics/__init__.py` — analytics module init
- [x] `src/mentat/analytics/kelly.py` — `compute_kelly_binary()`, `compute_kelly_general()`, `compute_kelly_from_trades()`, `compute_kelly_adjusted_ruin()`
- [x] `backtest/runner.py` — Added `position_size_mode="kelly"` with `kelly_fraction` field (modified)
- [x] `tests/test_kelly.py` — 14 tests

#### M-PRD-053 — Tail Risk and CVaR Analytics

- [x] `src/mentat/analytics/tail_risk.py` — `TailRiskAnalyzer` with historical/parametric CVaR, ES decomposition, EVT/GPD, stress testing
- [x] `tests/test_tail_risk.py` — 16 tests

#### M-PRD-054 — Strategy Drift Detection

- [x] `src/mentat/analytics/strategy_drift.py` — `StrategyDriftDetector` with Sharpe CUSUM, IC decay, regime mismatch, composite drift score (0–100 with grades A–F)
- [x] Endpoint: `POST /api/strategy-drift/check`
- [x] `tests/test_strategy_drift.py` — 14 tests

#### M-PRD-055 — Execution Algorithm Optimization

- [x] `src/mentat/analytics/exec_algos.py` — `ExecAlgoSimulator` with TWAP/VWAP/optimal split, `compare_algorithms()`, `compute_optimal_split()`
- [x] `tests/test_exec_algos.py` — 16 tests

---

## New source modules (14)

| # | Module |
|---|--------|
| 1 | `src/mentat/api/job_store.py` |
| 2 | `src/mentat/api/lifespan.py` |
| 3 | `src/mentat/api/middleware.py` |
| 4 | `src/mentat/api/retention.py` |
| 5 | `src/mentat/api/scheduler.py` |
| 6 | `src/mentat/execution/pool.py` |
| 7 | `src/mentat/execution/retrain_executor.py` |
| 8 | `src/mentat/execution/promoter.py` |
| 9 | `src/mentat/execution/snapshot_aggregator.py` |
| 10 | `src/mentat/analytics/__init__.py` |
| 11 | `src/mentat/analytics/kelly.py` |
| 12 | `src/mentat/analytics/tail_risk.py` |
| 13 | `src/mentat/analytics/strategy_drift.py` |
| 14 | `src/mentat/analytics/exec_algos.py` |

---

## New API endpoints (21)

| Method | Path | PRD |
|--------|------|-----|
| GET | `/api/retention/policies` | M-PRD-046 |
| PUT | `/api/retention/policies/{name}` | M-PRD-046 |
| POST | `/api/retention/purge` | M-PRD-046 |
| GET | `/api/retention/history` | M-PRD-046 |
| GET | `/api/scheduler/status` | M-PRD-048 |
| POST | `/api/scheduler/start` | M-PRD-048 |
| POST | `/api/scheduler/stop` | M-PRD-048 |
| POST | `/api/scheduler/jobs/{id}/trigger` | M-PRD-048 |
| PUT | `/api/scheduler/jobs/{id}` | M-PRD-048 |
| POST | `/api/promotion/evaluate` | M-PRD-050 |
| POST | `/api/promotion/rollback/{id}` | M-PRD-050 |
| GET | `/api/promotion/history` | M-PRD-050 |
| GET | `/api/promotion/decisions/{id}` | M-PRD-050 |
| POST | `/api/snapshots/aggregate/{model_id}` | M-PRD-051 |
| GET | `/api/snapshots/summary/{model_id}` | M-PRD-051 |
| GET | `/api/snapshots/timeline/{model_id}` | M-PRD-051 |
| GET | `/api/snapshots/history` | M-PRD-051 |
| POST | `/api/strategy-drift/check` | M-PRD-054 |

---

## Test summary

| PRD | Test module | Tests |
|-----|-------------|-------|
| M-PRD-044 | `tests/test_job_store.py` | 18 |
| M-PRD-045 | `tests/test_db_pool.py` | 16 |
| M-PRD-046 | `tests/test_retention.py` | 14 |
| M-PRD-047 | `tests/test_structured_logging.py` | 12 |
| M-PRD-048 | `tests/test_scheduler.py` | 14 |
| M-PRD-049 | `tests/test_retrain_executor.py` | 16 |
| M-PRD-050 | `tests/test_promoter.py` | 17 |
| M-PRD-051 | `tests/test_snapshot_aggregator.py` | 14 |
| M-PRD-052 | `tests/test_kelly.py` | 14 |
| M-PRD-053 | `tests/test_tail_risk.py` | 16 |
| M-PRD-054 | `tests/test_strategy_drift.py` | 14 |
| M-PRD-055 | `tests/test_exec_algos.py` | 16 |
| Hardening | `tests/test_concurrent_stress.py` | 6 |
| **Total** | | **187** |

Pre-Phase 6 baseline: 715 tests. Post-Phase 6: 902 tests. Regressions: 0.

---

## Dependency graph (as executed)

```
Wave 1 (parallel):  044 Thread-Safe Job Stores
                    045 Database Hardening
                    047 Structured Logging
                    052 Kelly Criterion

Wave 2 (parallel):  046 Data Retention Policies       [depends on 044 job store]
                    048 Drift Monitor Scheduler        [depends on 045 DB pool]
                    053 Tail Risk + CVaR               [parallel with Wave 1 analytics]
                    055 Exec Algo Optimization         [parallel with Wave 1 analytics]

Wave 3 (parallel):  049 Auto-Execute Retraining        [depends on 045, 048]
                    051 Snapshot Aggregation            [depends on 044, 045]

Wave 4 (parallel):  050 Model Promotion Pipeline       [depends on 049]
                    054 Strategy Drift Detection        [depends on 052, 053]
```

---

## Post-completion hardening (done)

- [x] Migrated 4 duplicated in-memory job stores in `app.py` to shared `JobStore` instances (~200 lines removed)
- [x] Wired `RetrainExecutor.poll_and_execute()` into scheduler as `retrain_check` job (120s default interval)
- [x] Wired scheduler placeholders (`_check_leaders`, `_check_executions`, `_run_retention`) to real implementations
- [x] Concurrent stress test (`tests/test_concurrent_stress.py`): 6 tests validating thread safety of JobStore, ConnectionPool, and ExecutionDB under concurrent load
- [x] Server smoke test: all Phase 6 endpoints verified end-to-end

## Remaining tasks / blockers

- None — Phase 6 fully complete.

---

## Cross-repo work items

### Crank

**PRD:** `crank/docs/prds/PRD-P1-PHASE-6-mentat-phase6-ingestion-260304.md`

- `[repo: crank]` Consume Kelly sizing output (`kelly_fraction`) from `POST /api/kelly/sizing` for live position sizing — `config.rs`, `execution_safeguards.rs`.
- `[repo: crank]` Ingest tail risk thresholds (CVaR, ES) from `POST /api/tail-risk/cvar` to gate order submission under stress — `config.rs`, `execution_safeguards.rs`.
- `[repo: crank]` Apply execution algorithm recommendations from `POST /api/exec-algos/compare` when routing fills (TWAP/VWAP selection) — `exchange_executor.rs`.
- `[repo: crank]` Handle model promotion events: poll `GET /api/promotion/history` and swap active ONNX artifact on promotion — `inference.rs`, `config.rs`.
- `[repo: crank]` POST retraining approval to `POST /api/retraining/requests/{id}/approve` to trigger `RetrainExecutor.poll_and_execute()` — `main.rs`.
- `[repo: crank]` New `mentat_client.rs` module: reqwest HTTP client, `MENTAT_API_URL` env var, graceful degradation.

### Crank Control

**PRD:** `crank-control/docs/prd/PRD-P1-PHASE-6-mentat-phase6-ui-260304.md`

- `[repo: crank-control]` Scheduler dashboard: `GET /api/scheduler/status`, `POST start/stop`, `POST trigger`, `PUT configure` — `src/app/scheduler/page.tsx`.
- `[repo: crank-control]` Promotion history: `GET /api/promotion/history`, `GET decisions/{id}`, `POST rollback/{id}` — `src/app/promotions/page.tsx`.
- `[repo: crank-control]` Strategy drift score dashboard: `POST /api/strategy-drift/check` (composite 0–100, A–F grades) — `src/app/strategy-drift/page.tsx`.
- `[repo: crank-control]` Snapshot timeline: `POST aggregate`, `GET summary/timeline/history` with rolling 7d/30d/90d stat overlays — `src/app/snapshots/page.tsx`.
- `[repo: crank-control]` Retention policy management: `GET/PUT policies`, `POST purge`, `GET history` — `src/app/retention/page.tsx`.
- `[repo: crank-control]` Kelly calculator: `POST /api/kelly/sizing`, `POST /api/kelly/ruin` — `src/app/kelly/page.tsx`.
- `[repo: crank-control]` Tail risk + exec algos: `POST analyze/cvar`, `POST compare` — `src/app/risk-analytics/page.tsx`.
