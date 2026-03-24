# Feature Specification: API Layer

**Feature Branch**: `002-api-layer`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

---

## Overview

The Mentat API layer is a single-process FastAPI application that serves as the HTTP interface between Crank (execution engine), Crank Control (browser UI), and all Mentat subsystems. It currently lives in one 5,315-line god file (`api/app.py`) containing 190 endpoints, 26 singleton factories, and 18 global state variables with no domain-based module separation.

---

## Current File Inventory

### Core API Files

| File | Lines | Responsibility |
|------|-------|---------------|
| `api/app.py` | 5,315 | **Everything**: 190 endpoints, 26 singletons, 18 globals, 2 middleware classes, RBAC, metrics |
| `api/event_bus.py` | 419 | EventType enum, EventBus singleton, SSE publisher |
| `api/scheduler.py` | 475 | MentatScheduler, 7 scheduled jobs |
| `api/dragonfly_subscriber.py` | 591 | Crank -> Mentat event bridge via Redis/Dragonfly |
| `api/dragonfly.py` | 313 | Dragonfly bridge for event bus dual-write |
| `api/retention.py` | 698 | Data retention policies and purge logic |
| `api/lifespan.py` | 172 | FastAPI startup/shutdown lifecycle |
| `api/job_store.py` | 263 | Thread-safe JSON-persisted job store |
| `api/prometheus.py` | 212 | Prometheus metrics registry |
| `api/middleware.py` | 96 | CorrelationId middleware |
| `api/sse.py` | 98 | SSE streaming helpers |
| `api/__init__.py` | 5 | Re-exports `app` (shadows module name) |

### Endpoint Groups (in app.py)

| Group | Lines | Endpoints | Singletons | Description |
|-------|-------|-----------|------------|-------------|
| **Infrastructure** | 268-523 | 8 | — | Health, readyz, livez, metrics, API discovery, Prometheus scrape |
| **Auth / RBAC** | 151-435 | 4 | — | Wire-ready RBAC (header-based), roles, permissions |
| **Data** | 348-408 | 1 | — | Binance historical download trigger |
| **Models** | 548-910 | 16 | `_get_model_contract` | CRUD, upload, contract, feature stats, drift, compare (+ /api/ml/ aliases) |
| **Backtest** | 910-1418 | 14 | — | Run backtest, parameter search, job management, Monte Carlo (+ /api/ml/ aliases) |
| **Polymarket Analysis** | 1419-1982 | 16 | `_get_monitor_db`, `_get_reputation_engine`, `_get_reputation_db` | Analyze, diagnostics, factors, quality, config, reputation, monitoring, alerts |
| **Portfolio** | 1689-1760, 2750-2802 | 4 | — | Polymarket portfolio optimize, cross-venue portfolio |
| **Strategies / AB Testing** | 2007-2345 | 10 | `_get_strategy_registry`, `_get_ab_registry` | Strategy CRUD, AB test lifecycle, activation, validation |
| **Venues / Kalshi** | 2113-2465 | 3 | — | Venue listing, Kalshi bundle |
| **Execution** | 2466-2748 | 10 | `_get_execution_db`, `_get_retraining_queue` | Trade ingestion, settlement, metrics, drift check, attribution |
| **Discovery / Migration** | 2818-2920 | 5 | `_get_discovery_pipeline`, `_get_migration_tracker` | Leader discovery scan, migration scan, aliases |
| **Rebalancing / Portfolio Tracking** | 2914-3039 | 8 | `_get_rebalancing_reactor`, `_get_portfolio_tracker` | Reactor control, portfolio history/performance, copy-trading backtest |
| **Retraining** | 3102-3228 | 7 | — | Request/approve/reject retraining, AB roles |
| **Forecasting** | 3231-3305 | 4 | `_get_vol_forecast_service` | Vol-transition predict, calibration, status, reload |
| **Microstructure** | 3308-3508 | 5 | — | Kyle's lambda, liquidity score, slippage predict/calibrate, rolling lambda |
| **Inference** | 3509-3662 | 4 | — | Inference jobs CRUD, promote to strategy |
| **Ruin / Risk** | 3664-3752 | 3 | — | Ruin analysis, job management |
| **Artifacts** | 2007-2030, 3753-3783 | 3 | — | List artifacts, download artifact files |
| **Retention** | 3777-3862 | 4 | `_get_retention_manager` | Policies CRUD, purge trigger, history |
| **Scheduler** | 3854-3920 | 5 | `_get_scheduler` | Status, start, stop, trigger job, configure job |
| **Snapshots** | 3915-3966 | 4 | `_get_snapshot_aggregator` | Aggregate, summary, timeline, history |
| **Promotion** | 3969-4045 | 4 | `_get_retrain_executor`, `_get_model_promoter` | Evaluate, rollback, history, decision detail |
| **Strategy Drift** | 4047-4083 | 1 | — | Drift check |
| **Kelly / Tail Risk / Exec Algos** | 4085-4222 | 6 | — | Kelly sizing, ruin threshold, CVaR, stress test, algo compare/simulate/split |
| **Events / SSE** | 4225-4290 | 4 | — | SSE stream, history, subscribers, event types |
| **Governance** | 4292-4404 | 7 | — | Audit log, lineage, model cards CRUD, promotion decisions |
| **DB Migrations** | 4406-4443 | 1 | — | Migration status |
| **Alerting** | 4425-4527 | 5 | `_get_alerting_pipeline` | Rules CRUD, test, stats |
| **Dragonfly** | 4528-4558 | 2 | — | Subscriber status, Crank state |
| **Features** | 4560-4960 | 16 | `_get_feature_store_db`, `_get_feature_registry`, `_get_streaming_engine`, `_get_feature_cache`, `_get_serving_metrics` | Registry, sets, values, ingest, streaming engine, serving, walk-forward backtest, portfolio backtest |
| **Research** | 4979-5315 | 8 | `_ensure_research_registries` | Analyses, indexers, calibration, feature bridge, fee accuracy |

**Total: 190 endpoints, 26 singletons, 18 global state variables in one file.**

### Global Mutable State (18 variables)

| Category | Variables | Risk |
|----------|-----------|------|
| Request metrics | `_metrics_start_time`, `_metrics_requests`, `_metrics_by_status`, `_metrics_latencies` | Low — telemetry only |
| Job stores | `_backtest_store`, `_param_search_store`, `_inference_store`, `_ruin_store` | Medium — shared mutation |
| RBAC config | `_RBAC_ROLES`, `_RBAC_ROLE_PERMISSIONS` | Low — read-only after init |
| Caches | `_POLYMARKET_CACHE`, `_PORTFOLIO_CURRENT`, `_MONITOR_CONFIGS`, `_CROSS_VENUE_PORTFOLIO` | **High** — mutable dicts shared across endpoints with no explicit locking |
| Constants | `_SAFE_NAME_RE`, `_SAFE_RESEARCH_NAME_RE`, `_MAX_LATENCIES`, `_PIPELINE_CONFIG_FIELDS`, `_MODEL_ARTIFACT_SUFFIXES` | None — immutable |
| Init flags | `_shared_backend_shutdown_registered`, `_research_registries_initialized` | Low — set-once |

---

## User Scenarios & Testing

### User Story 1 - Crank Control Integration (Priority: P1)

As Crank Control (browser UI), I want a comprehensive REST API with CORS, RBAC, model management, backtest execution, and real-time SSE events so that operators can manage the entire ML/trading pipeline from a single dashboard.

**Acceptance Scenarios**:

1. **Given** a browser client, **When** it calls `GET /api/health`, **Then** it receives service status with DB connectivity, model count, and ONNX runtime availability.
2. **Given** CORS is configured for `localhost:3000`, **When** a browser makes a cross-origin request, **Then** it receives proper CORS headers.
3. **Given** an SSE connection to `/api/events/stream`, **When** events are published to the event bus, **Then** the browser receives them in real-time.

### User Story 2 - Crank Execution Feedback (Priority: P1)

As Crank (execution engine), I want to POST trade results and settlement events so that Mentat can track execution quality, compute attribution, detect drift, and update reputation.

**Acceptance Scenarios**:

1. **Given** a completed trade, **When** Crank POSTs to `/api/execution/trades`, **Then** the trade is persisted and execution metrics are updated.
2. **Given** a settled trade, **When** Crank PATCHes `/api/execution/trades/{id}/settle`, **Then** attribution is auto-computed and reputation is updated.
3. **Given** execution metrics exceed drift thresholds, **When** drift check runs, **Then** alerts are emitted and retraining may be triggered.

### User Story 3 - Model Lifecycle (Priority: P1)

As an operator, I want to upload, validate, compare, and promote ML models so that the best model is always serving in production.

**Acceptance Scenarios**:

1. **Given** a ZIP bundle with ONNX + feature_config + short_doc, **When** uploaded via `POST /api/models/upload`, **Then** the bundle is validated (ONNX inference check, feature config match) and extracted.
2. **Given** two model IDs, **When** `GET /api/models/compare` is called, **Then** side-by-side metrics comparison is returned.

### User Story 4 - Observability (Priority: P1)

As an SRE, I want health probes, Prometheus metrics, request correlation IDs, and scheduler observability so that the system is monitorable in production.

**Acceptance Scenarios**:

1. **Given** a K8s deployment, **When** `/api/readyz` is called, **Then** 200 if DB is reachable, 503 if not.
2. **Given** Prometheus is scraping, **When** `/metrics` is called, **Then** request latency histograms, counters, and custom gauges are returned.
3. **Given** any request, **When** it's processed, **Then** `X-Request-Id` header is set and correlation context is available in logs.

### User Story 5 - Graceful Lifecycle (Priority: P2)

As the platform, I want startup to wait for DB readiness with exponential backoff, run pending migrations, and initialize all subsystems, then shutdown to drain cleanly.

**Acceptance Scenarios**:

1. **Given** DB is not ready at startup, **When** lifespan starts, **Then** it retries up to 10 times with exponential backoff before entering degraded mode.
2. **Given** registered shutdown callbacks, **When** SIGTERM is received, **Then** all callbacks execute in reverse order and resources are released.

---

## Requirements

### Functional Requirements

#### Application Core

- **FR-001**: System MUST serve a FastAPI application with CORS, metrics middleware, Prometheus middleware, and correlation ID middleware.
- **FR-002**: System MUST support configurable CORS origins via `MENTAT_CORS_ORIGINS` (default: `http://localhost:3000`).
- **FR-003**: System MUST provide `/api` and `/api/ml` discovery endpoints listing all available routes.
- **FR-004**: System MUST re-export the FastAPI `app` instance from `mentat.api.__init__` for ASGI servers.

#### Health & Probes

- **FR-010**: `GET /api/health` MUST return service status with checks for DB, models dir, and ONNX runtime. MUST always return 200 (for Crank Control).
- **FR-011**: `GET /api/readyz` MUST return 200 when DB is reachable, 503 when not (for K8s).
- **FR-012**: `GET /api/livez` MUST always return 200 (liveness probe).
- **FR-013**: `GET /api/metrics` MUST return uptime, request counts by path/status, and latency percentiles (p50, p95).
- **FR-014**: `GET /metrics` MUST return Prometheus text format from the dedicated registry.

#### Auth / RBAC

- **FR-020**: System MUST support wire-ready RBAC with 3 roles: viewer, operator, admin.
- **FR-021**: System MUST extract principal from `X-User-Id` and `X-Roles` headers, falling back to `MENTAT_RBAC_DEFAULT_USER` and `MENTAT_RBAC_DEFAULT_ROLES` env vars.
- **FR-022**: `GET /api/auth/me` MUST return current principal with user_id, roles, and permissions.
- **FR-023**: `GET /api/roles` MUST return role definitions.

#### Model Management

- **FR-030**: `GET /api/models` MUST list models with pagination (limit/offset) and `X-Total-Count` header.
- **FR-031**: `POST /api/models/upload` MUST validate ZIP bundles (exactly 1 .onnx, matching feature_config, short_doc) and run ONNX inference check.
- **FR-032**: `DELETE /api/models/{name}` MUST remove all known artifact files for the model.
- **FR-033**: `GET /api/models/{name}/contract` MUST return the feature contract (names, window, normalization, stats).
- **FR-034**: `GET /api/models/compare` MUST compare two models side-by-side.
- **FR-035**: System MUST enforce upload size limit via `MENTAT_MAX_UPLOAD_BYTES` (default 50 MiB).
- **FR-036**: System MUST validate model names against `_SAFE_NAME_RE` to prevent path injection.
- **FR-037**: All `/api/models/*` endpoints MUST have `/api/ml/models/*` aliases for Crank Control.

#### Backtest

- **FR-040**: `POST /api/backtest` MUST run ONNX-based backtest and return PnL metrics.
- **FR-041**: `POST /api/backtest/jobs` MUST queue async backtest jobs via JobStore.
- **FR-042**: `POST /api/backtest/parameter-search/jobs` MUST support grid and random hyperparameter search.
- **FR-043**: `GET /api/backtest/jobs/compare` MUST compare multiple completed backtest results.
- **FR-044**: All `/api/backtest/*` endpoints MUST have `/api/ml/backtest/*` aliases.

#### Execution

- **FR-050**: `POST /api/execution/trades` MUST ingest trade results from Crank with validation.
- **FR-051**: `PATCH /api/execution/trades/{id}/settle` MUST process settlement, auto-compute attribution, and update reputation.
- **FR-052**: `GET /api/execution/metrics/{model_id}` MUST return execution quality metrics.
- **FR-053**: `POST /api/execution/check-drift/{model_id}` MUST run drift detection and optionally trigger retraining.
- **FR-054**: `GET /api/execution/attribution/*` MUST expose portfolio-level, per-leader, and per-trade attribution.

#### Polymarket / Discovery / Reputation

- **FR-060**: Covered by Spec 001 (Leader Discovery Pipeline). Endpoints include analyze, diagnostics, factors, quality, config, reputation, monitoring, discovery, migration.

#### Rebalancing / Portfolio

- **FR-070**: System MUST provide reactor control endpoints (start, stop, configure, status, history).
- **FR-071**: System MUST provide portfolio tracking (history, performance) and copy-trading backtest.
- **FR-072**: System MUST provide cross-venue portfolio optimization and current state.

#### Strategies / AB Testing

- **FR-080**: System MUST provide strategy CRUD (list, get, activate, validate).
- **FR-081**: System MUST provide AB test lifecycle (create, list, get, delete) with statistical analysis.

#### Retraining

- **FR-090**: System MUST provide retraining request lifecycle (create, list, approve, reject).
- **FR-091**: System MUST support AB role assignment per strategy.

#### Inference

- **FR-100**: System MUST provide inference job CRUD (create, list, get) and promotion to strategy.

#### Risk & Analytics

- **FR-110**: System MUST provide Kelly criterion sizing and ruin threshold calculation.
- **FR-111**: System MUST provide tail risk analysis (CVaR, stress test).
- **FR-112**: System MUST provide execution algorithm comparison, simulation, and optimal split.
- **FR-113**: System MUST provide ruin analysis with async job management.
- **FR-114**: System MUST provide strategy drift checking.

#### Microstructure

- **FR-120**: System MUST provide Kyle's lambda estimation (single and rolling window).
- **FR-121**: System MUST provide liquidity scoring, slippage prediction, and slippage calibration.

#### Forecasting

- **FR-130**: System MUST provide vol-transition prediction, calibration view, status, and model reload.

#### Events / SSE

- **FR-140**: `GET /api/events/stream` MUST provide SSE streaming with keepalive.
- **FR-141**: System MUST provide event history, subscriber list, and event type enumeration.

#### Governance

- **FR-150**: System MUST provide audit log querying with filtering.
- **FR-151**: System MUST provide model lineage and lineage graph endpoints.
- **FR-152**: System MUST provide model cards CRUD (list, get, create/update).
- **FR-153**: System MUST provide promotion decision history and detail.

#### Feature Store

- **FR-160**: System MUST provide feature registry (list, register, get, seed).
- **FR-161**: System MUST provide feature set management (list, create).
- **FR-162**: System MUST provide feature values (store, retrieve, ingest for streaming).
- **FR-163**: System MUST provide streaming engine status and latest/historical feature serving.
- **FR-164**: System MUST provide feature serving metrics.

#### Research

- **FR-170**: System MUST provide research analysis listing and execution.
- **FR-171**: System MUST provide research indexer listing and execution.
- **FR-172**: System MUST provide calibration data per venue and fee accuracy reports.
- **FR-173**: System MUST provide research feature bridge (register, list).

#### Scheduler

- **FR-180**: System MUST provide scheduler control (status, start, stop, trigger job, configure job).
- **FR-181**: Scheduler MUST auto-start on lifespan startup when `MENTAT_AUTO_SCHEDULER=1`.

#### Retention

- **FR-190**: System MUST provide retention policy management (list, update) and manual purge trigger.
- **FR-191**: System MUST provide purge history.

#### Lifecycle

- **FR-200**: Lifespan MUST wait for DB with exponential backoff (10 retries, max 30s delay).
- **FR-201**: Lifespan MUST run pending database migrations on startup.
- **FR-202**: Lifespan MUST initialize event bus, Dragonfly bridge, Dragonfly subscriber, scheduler, and rebalancing reactor.
- **FR-203**: Lifespan MUST execute all registered shutdown callbacks in reverse order on exit.
- **FR-204**: System MUST return 503 for transient DB errors (OperationalError, connection, pool, timeout) so Crank can retry.

#### Middleware

- **FR-210**: CorrelationIdMiddleware MUST assign `X-Request-Id` to every request and set it as response header.
- **FR-211**: CorrelationIdMiddleware MUST extract job_id and model_id from path parameters for structured logging.
- **FR-212**: MetricsMiddleware MUST track request counts by path/status and latency (circular buffer, max 10k).
- **FR-213**: PrometheusMiddleware MUST record request latency histograms and counters to the Prometheus registry.

#### Singleton Management

- **FR-220**: All 26 singleton factories MUST use lazy initialization (called on first request, not at import time).
- **FR-221**: All singletons requiring DB MUST call `_ensure_shared_backend_shutdown()` to register cleanup.
- **FR-222**: Singleton pattern MUST be thread-safe for concurrent request handling.

---

## Key Entities

- **FastAPI app**: The ASGI application instance, re-exported from `__init__.py`.
- **JobStore**: Thread-safe JSON-persisted async job management (backtest, param search, inference, ruin).
- **MetricsMiddleware / PrometheusMiddleware**: Request-level telemetry collection.
- **CorrelationIdMiddleware**: Request correlation for structured logging.
- **Lifespan**: Startup/shutdown orchestrator with DB readiness, migrations, subsystem init.
- **26 Singleton Factories**: Lazy-initialized service instances (DB backends, engines, registries, pipelines).
- **4 In-Memory Caches**: `_POLYMARKET_CACHE`, `_PORTFOLIO_CURRENT`, `_MONITOR_CONFIGS`, `_CROSS_VENUE_PORTFOLIO`.

---

## Dependencies

- **Spec 001**: Leader Discovery Pipeline (endpoints in polymarket/discovery/migration groups).
- **DatabaseBackend**: PostgreSQL via `mentat.db.factory.get_backend()`.
- **Event Bus**: `mentat.api.event_bus` for SSE and inter-subsystem communication.
- **Scheduler**: `mentat.api.scheduler` for periodic jobs.
- **Prometheus**: `mentat.api.prometheus` for metrics registry.
- **All domain modules**: Every `src/mentat/*` module is imported by at least one endpoint group.

---

## Success Criteria

- **SC-001**: All 190 endpoints return correct HTTP status codes and response shapes.
- **SC-002**: Health, readyz, and livez probes are independently testable.
- **SC-003**: CORS headers are present for configured origins.
- **SC-004**: X-Request-Id is present on all responses.
- **SC-005**: Prometheus metrics accurately reflect request counts and latencies.
- **SC-006**: Startup completes successfully with DB available within 30s.
- **SC-007**: Shutdown completes within 10s, all resources released.

---

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- `mentat/api/__init__.py` re-exports `app`, which shadows the `mentat.api.app` module name. Use `importlib.import_module("mentat.api.app")` or `sys.modules["mentat.api.app"]` to get the actual module when needed.
- All 190 endpoints are registered directly on the `app` object (no APIRouter usage).
- Many endpoint groups duplicate logic with `/api/ml/*` aliases for Crank Control compatibility.
- The `_POLYMARKET_CACHE` dict is mutated by the analyze endpoint and read by reputation, diagnostics, and other endpoints — no explicit locking.
- Singleton factories use a pattern of `_instance` attribute on the function itself or module-level variables — no `functools.lru_cache` or `@singleton` decorator.
- The lifespan imports from `mentat.api.app` (circular dependency managed by lazy import).

---

## Known Gaps — Structural Debt

### Critical: God File

`app.py` at 5,315 lines with 190 endpoints is the primary structural problem in the codebase. This creates:

1. **Merge conflicts**: Any two features touching the API will conflict.
2. **Import time**: Every endpoint group's imports execute on module load, even if only one group is needed.
3. **Cognitive load**: Finding an endpoint requires searching 5k+ lines.
4. **Testing isolation**: Test fixtures must import the entire app module.
5. **No access control boundaries**: Every endpoint has access to every singleton and every cache.

### Critical: Shared Mutable State

4 in-memory caches (`_POLYMARKET_CACHE`, `_PORTFOLIO_CURRENT`, `_MONITOR_CONFIGS`, `_CROSS_VENUE_PORTFOLIO`) are plain dicts mutated across endpoint groups with no locking. This is a data race in concurrent request scenarios.

### Moderate: No APIRouter Usage

FastAPI's `APIRouter` exists precisely for decomposing large apps into domain modules with shared dependencies and prefixes. Zero routers are used.

### Moderate: Alias Duplication

`/api/ml/*` endpoints duplicate `/api/*` endpoints verbatim. These should be router includes with prefix, not copy-pasted functions.

### Minor: Singleton Pattern Inconsistency

26 factories use ad-hoc lazy init patterns. Should be standardized (e.g., `@functools.lru_cache(maxsize=1)` or a shared singleton decorator).

---

## Test Coverage

| Test File | Tests | Groups Covered |
|-----------|-------|----------------|
| `test_api.py` | 41 | Health, models, backtest, upload, contract, feature stats |
| `test_api_integration_shapes.py` | 10 | Response shape validation across endpoints |
| `test_polymarket_api.py` | 14 | Polymarket analyze, diagnostics, factors |
| `test_attribution_api.py` | 10 | Execution attribution endpoints |
| `test_governance_api.py` | 13 | Governance audit log, lineage, model cards |
| `test_inference_api.py` | 16 | Inference job CRUD, promotion |
| `test_ruin_api.py` | 16 | Ruin analysis, job management |
| `test_vol_forecast_api.py` | 6 | Volatility forecasting |
| `test_reputation_api.py` | 8 | Reputation CRUD (from Spec 001) |
| `test_discovery_pipeline.py` | 3 | Discovery API smoke tests (from Spec 001) |
| **Total** | **137** | ~72% of endpoint groups have some coverage |

### Untested endpoint groups:
- Rebalancing / reactor control
- Portfolio tracking / copy-trading backtest
- Strategies / AB testing
- Retraining lifecycle
- Kelly / tail risk / exec algos
- Microstructure
- Feature store / streaming
- Research
- Alerting
- Scheduler control
- Retention
- Snapshots / promotion
- Dragonfly status
- Events / SSE streaming
