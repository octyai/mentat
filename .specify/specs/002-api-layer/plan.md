# Implementation Plan: API Layer

**Branch**: `002-api-layer` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture and target decomposition.

## Summary

The Mentat API layer is a monolithic FastAPI application that needs decomposition from a 5,315-line god file into domain-scoped router modules. This plan documents the current architecture and defines the target structure for the split.

## Technical Context

**Language/Version**: Python 3.12+
**Framework**: FastAPI 0.100+ with Starlette
**Primary Dependencies**:
- `fastapi` / `starlette` — HTTP framework, ASGI, SSE, middleware
- `pydantic` — Request/response validation
- `psycopg3` / `psycopg_pool` — PostgreSQL backend
- `prometheus_client` — Metrics exposition
- `redis` / `dragonfly` — Event bridge (optional)
- `onnxruntime` — Model validation on upload

**Performance Goals**:
- Health/readyz: < 50ms
- Single-entity queries: < 500ms
- Backtest execution: async via JobStore (minutes)
- SSE: persistent connection with 30s keepalive

## Current Architecture (Single File)

```
api/app.py (5,315 lines)
├── Imports (50 lines)
├── Helpers & RBAC (200 lines)
├── Middleware classes (50 lines)
├── FastAPI app init (15 lines)
├── Infrastructure endpoints (255 lines)
├── Model management endpoints (365 lines)
├── Backtest endpoints (508 lines)
├── Polymarket endpoints (563 lines)
├── Strategy/AB/Venue endpoints (340 lines)
├── Execution endpoints (282 lines)
├── Discovery/Rebalancing endpoints (220 lines)
├── Retraining/Forecasting endpoints (200 lines)
├── Microstructure/Inference endpoints (300 lines)
├── Ruin/Retention/Scheduler endpoints (250 lines)
├── Snapshots/Promotion endpoints (130 lines)
├── Analytics endpoints (180 lines)
├── Events/Governance endpoints (195 lines)
├── Alerting/Dragonfly endpoints (135 lines)
├── Feature store endpoints (430 lines)
└── Research endpoints (335 lines)

api/event_bus.py          (419 lines) — already separated
api/scheduler.py          (475 lines) — already separated
api/dragonfly_subscriber.py (591 lines) — already separated
api/dragonfly.py          (313 lines) — already separated
api/retention.py          (698 lines) — already separated
api/lifespan.py           (172 lines) — already separated
api/job_store.py          (263 lines) — already separated
api/prometheus.py         (212 lines) — already separated
api/middleware.py          (96 lines) — already separated
api/sse.py                 (98 lines) — already separated
```

## Target Architecture (Router Decomposition)

```
api/
├── __init__.py             — re-export app (unchanged contract)
├── app.py                  — SLIM: FastAPI init, middleware, lifespan, health probes (~200 lines)
├── singletons.py           — all 26 factory functions + shared state (~400 lines)
├── routes/
│   ├── __init__.py
│   ├── models.py           — /api/models/*, /api/ml/models/* (16 endpoints)
│   ├── backtest.py         — /api/backtest/*, /api/ml/backtest/* (14 endpoints)
│   ├── polymarket.py       — /api/polymarket/* (16 endpoints)
│   ├── execution.py        — /api/execution/* (10 endpoints)
│   ├── discovery.py        — /api/discovery/*, /api/migration/* (5 endpoints)
│   ├── rebalancing.py      — /api/rebalancing/*, /api/portfolio/* (8 endpoints)
│   ├── strategies.py       — /api/strategies/*, /api/ab-tests/*, /api/venues/* (13 endpoints)
│   ├── retraining.py       — /api/retraining/* (7 endpoints)
│   ├── inference.py        — /api/inference/* (4 endpoints)
│   ├── risk.py             — /api/kelly/*, /api/tail-risk/*, /api/exec-algos/*, /api/ruin/* (9 endpoints)
│   ├── microstructure.py   — /api/microstructure/* (5 endpoints)
│   ├── forecasting.py      — /api/forecasting/* (4 endpoints)
│   ├── features.py         — /api/features/* (16 endpoints)
│   ├── governance.py       — /api/governance/*, /api/migrations/* (8 endpoints)
│   ├── events.py           — /api/events/* (4 endpoints)
│   ├── alerting.py         — /api/alerting/* (5 endpoints)
│   ├── research.py         — /api/research/* (8 endpoints)
│   ├── scheduler_routes.py — /api/scheduler/* (5 endpoints)
│   ├── retention_routes.py — /api/retention/* (4 endpoints)
│   ├── snapshots.py        — /api/snapshots/*, /api/promotion/* (8 endpoints)
│   ├── artifacts.py        — /api/artifacts/* (3 endpoints)
│   ├── auth.py             — /api/auth/*, /api/roles (4 endpoints)
│   └── data.py             — /api/data/* (1 endpoint)
├── event_bus.py            — (unchanged)
├── scheduler.py            — (unchanged)
├── dragonfly_subscriber.py — (unchanged)
├── dragonfly.py            — (unchanged)
├── retention.py            — (unchanged)
├── lifespan.py             — (unchanged, but imports from singletons.py)
├── job_store.py            — (unchanged)
├── prometheus.py           — (unchanged)
├── middleware.py           — (unchanged)
└── sse.py                  — (unchanged)
```

### Key Design Decisions

1. **APIRouter per domain**: Each route module creates an `APIRouter` with appropriate prefix and tags. `app.py` includes all routers.
2. **Singletons extracted**: All 26 `_get_*` factories move to `singletons.py`. Route modules import from there, breaking the circular dependency where lifespan imports from app.
3. **Shared state centralized**: The 4 mutable caches + 4 job stores move to `singletons.py` with explicit thread-safe wrappers.
4. **ML alias routers**: Instead of duplicating endpoints, use `app.include_router(models_router, prefix="/api/ml")` alongside `app.include_router(models_router, prefix="/api")`.
5. **No behavior change**: The split is purely structural. Every endpoint keeps its exact path, params, and response shape. Tests must pass without modification.
6. **app.py stays slim**: Only FastAPI init, middleware registration, router includes, and health/readyz/livez probes remain in app.py.

### Migration Strategy

The split should be done in phases to keep each commit reviewable and tests passing:

**Phase 1**: Extract `singletons.py` (all factories + state). Update all internal references.
**Phase 2**: Extract route modules one at a time (largest/most-conflicted first: models, backtest, polymarket).
**Phase 3**: Convert `/api/ml/*` aliases to dual-prefix router includes.
**Phase 4**: Add thread-safety wrappers to shared caches.

## Project Structure

```text
src/mentat/api/
  app.py                    # 5,315 lines (current)
  event_bus.py              # EventType enum, EventBus
  scheduler.py              # MentatScheduler, 7 jobs
  dragonfly_subscriber.py   # Crank→Mentat bridge
  dragonfly.py              # Event bus dual-write
  retention.py              # Retention policies
  lifespan.py               # Startup/shutdown
  job_store.py              # Thread-safe job persistence
  prometheus.py             # Prometheus registry
  middleware.py             # CorrelationId middleware
  sse.py                    # SSE helpers
  __init__.py               # Re-exports app

tests/
  test_api.py                    # 41 tests — health, models, backtest
  test_api_integration_shapes.py # 10 tests — response shapes
  test_polymarket_api.py         # 14 tests — polymarket analysis
  test_attribution_api.py        # 10 tests — execution attribution
  test_governance_api.py         # 13 tests — governance
  test_inference_api.py          # 16 tests — inference jobs
  test_ruin_api.py               # 16 tests — ruin analysis
  test_vol_forecast_api.py       #  6 tests — forecasting
  test_reputation_api.py         #  8 tests — reputation (Spec 001)
  test_discovery_pipeline.py     #  3 tests — discovery API (Spec 001)
```

## Testing

- 137 API-level tests across 10 test files
- ~28% of endpoint groups have zero test coverage
- Tests import `mentat.api.app` module directly — split must preserve this import path
- TestClient pattern: `TestClient(mod.app)` — unchanged

## Future Considerations

1. **Request validation**: Many endpoints do manual dict validation. Migrate to Pydantic request models.
2. **Dependency injection**: Replace singleton factories with FastAPI `Depends()` for testability.
3. **Rate limiting**: No rate limiting exists. Add for external-facing endpoints.
4. **API versioning**: No versioning scheme. Consider `/api/v1/` prefix.
5. **OpenAPI tags**: Routers enable proper OpenAPI tag grouping for documentation.
6. **Test coverage**: Fill gaps for untested endpoint groups (rebalancing, strategies, features, research, alerting).
