# Tasks: API Layer

**Spec**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

## Review Backfilled Spec

- [ ] Review generated endpoint inventory for accuracy (190 count)
- [ ] Verify all endpoint groups are correctly categorized
- [ ] Confirm singleton factory inventory (26 count)
- [ ] Validate shared state inventory (18 count)
- [ ] Mark spec status as "Draft" or "Approved"

---

## P0 — God File Decomposition

### Phase 1: Extract Singletons (prerequisite for all route extraction)

- [ ] **TASK-001**: Create `api/singletons.py` with all 26 `_get_*` factory functions
- [ ] **TASK-002**: Move 4 job stores (`_backtest_store`, `_param_search_store`, `_inference_store`, `_ruin_store`) to `singletons.py`
- [ ] **TASK-003**: Move 4 in-memory caches (`_POLYMARKET_CACHE`, `_PORTFOLIO_CURRENT`, `_MONITOR_CONFIGS`, `_CROSS_VENUE_PORTFOLIO`) to `singletons.py`
- [ ] **TASK-004**: Move RBAC config (`_RBAC_ROLES`, `_RBAC_ROLE_PERMISSIONS`, helper functions) to `singletons.py`
- [ ] **TASK-005**: Move shared helpers (`_resolve_path`, `_validate_model_name`, `_db_error_status`, `_models_dir`, `_base_dir`, `_max_upload_bytes`) to `singletons.py`
- [ ] **TASK-006**: Update all references in `app.py`, `lifespan.py`, `scheduler.py` to import from `singletons.py`
- [ ] **TASK-007**: Run full test suite — zero test failures allowed

### Phase 2: Extract Route Modules (one per commit, largest first)

Each task: create `api/routes/{module}.py` with `APIRouter`, move endpoints, update `app.py` to `include_router()`.

- [ ] **TASK-010**: Create `api/routes/__init__.py`
- [ ] **TASK-011**: Extract `api/routes/models.py` — 16 endpoints (`/api/models/*`, `/api/ml/models/*`)
- [ ] **TASK-012**: Extract `api/routes/backtest.py` — 14 endpoints (`/api/backtest/*`, `/api/ml/backtest/*`)
- [ ] **TASK-013**: Extract `api/routes/polymarket.py` — 16 endpoints (`/api/polymarket/*`)
- [ ] **TASK-014**: Extract `api/routes/execution.py` — 10 endpoints (`/api/execution/*`)
- [ ] **TASK-015**: Extract `api/routes/features.py` — 16 endpoints (`/api/features/*`)
- [ ] **TASK-016**: Extract `api/routes/strategies.py` — 13 endpoints (`/api/strategies/*`, `/api/ab-tests/*`, `/api/venues/*`)
- [ ] **TASK-017**: Extract `api/routes/risk.py` — 9 endpoints (`/api/kelly/*`, `/api/tail-risk/*`, `/api/exec-algos/*`, `/api/ruin/*`)
- [ ] **TASK-018**: Extract `api/routes/research.py` — 8 endpoints (`/api/research/*`)
- [ ] **TASK-019**: Extract `api/routes/governance.py` — 8 endpoints (`/api/governance/*`, `/api/migrations/*`)
- [ ] **TASK-020**: Extract `api/routes/rebalancing.py` — 8 endpoints (`/api/rebalancing/*`, `/api/portfolio/*`)
- [ ] **TASK-021**: Extract `api/routes/retraining.py` — 7 endpoints (`/api/retraining/*`)
- [ ] **TASK-022**: Extract `api/routes/discovery.py` — 5 endpoints (`/api/discovery/*`, `/api/migration/*`)
- [ ] **TASK-023**: Extract `api/routes/microstructure.py` — 5 endpoints (`/api/microstructure/*`)
- [ ] **TASK-024**: Extract `api/routes/alerting.py` — 5 endpoints (`/api/alerting/*`)
- [ ] **TASK-025**: Extract `api/routes/scheduler_routes.py` — 5 endpoints (`/api/scheduler/*`)
- [ ] **TASK-026**: Extract `api/routes/events.py` — 4 endpoints (`/api/events/*`)
- [ ] **TASK-027**: Extract `api/routes/inference.py` — 4 endpoints (`/api/inference/*`)
- [ ] **TASK-028**: Extract `api/routes/forecasting.py` — 4 endpoints (`/api/forecasting/*`)
- [ ] **TASK-029**: Extract `api/routes/retention_routes.py` — 4 endpoints (`/api/retention/*`)
- [ ] **TASK-030**: Extract `api/routes/snapshots.py` — 8 endpoints (`/api/snapshots/*`, `/api/promotion/*`)
- [ ] **TASK-031**: Extract `api/routes/auth.py` — 4 endpoints (`/api/auth/*`, `/api/roles`)
- [ ] **TASK-032**: Extract `api/routes/artifacts.py` — 3 endpoints (`/api/artifacts/*`)
- [ ] **TASK-033**: Extract `api/routes/data.py` — 1 endpoint (`/api/data/*`)
- [ ] **TASK-034**: Verify `app.py` is now < 250 lines (init + middleware + router includes + health probes)
- [ ] **TASK-035**: Run full test suite — zero test failures allowed

### Phase 3: Eliminate ML Alias Duplication

- [ ] **TASK-040**: Convert `/api/ml/models/*` aliases to dual-prefix router include
- [ ] **TASK-041**: Convert `/api/ml/backtest/*` aliases to dual-prefix router include
- [ ] **TASK-042**: Convert `/api/ml/auth/*` and `/api/ml/roles` aliases to dual-prefix router include
- [ ] **TASK-043**: Convert `/api/ml/health` alias to dual-prefix router include
- [ ] **TASK-044**: Verify all `/api/ml/*` paths still resolve correctly
- [ ] **TASK-045**: Run full test suite

---

## P1 — Shared State Safety

- [ ] **TASK-050**: Add `threading.Lock` guards to `_POLYMARKET_CACHE` mutations
- [ ] **TASK-051**: Add `threading.Lock` guards to `_PORTFOLIO_CURRENT` mutations
- [ ] **TASK-052**: Add `threading.Lock` guards to `_MONITOR_CONFIGS` mutations
- [ ] **TASK-053**: Add `threading.Lock` guards to `_CROSS_VENUE_PORTFOLIO` mutations
- [ ] **TASK-054**: Standardize singleton factory pattern (pick one: `lru_cache`, `_instance` attr, or decorator)

---

## P2 — Test Coverage Gaps

Endpoint groups with zero API-level tests:

- [ ] **TASK-060**: Add tests for rebalancing/reactor control endpoints
- [ ] **TASK-061**: Add tests for portfolio tracking endpoints
- [ ] **TASK-062**: Add tests for strategy CRUD endpoints
- [ ] **TASK-063**: Add tests for AB test lifecycle endpoints
- [ ] **TASK-064**: Add tests for retraining lifecycle endpoints
- [ ] **TASK-065**: Add tests for Kelly/tail-risk/exec-algo endpoints
- [ ] **TASK-066**: Add tests for microstructure endpoints
- [ ] **TASK-067**: Add tests for feature store endpoints
- [ ] **TASK-068**: Add tests for research endpoints
- [ ] **TASK-069**: Add tests for alerting endpoints
- [ ] **TASK-070**: Add tests for scheduler control endpoints
- [ ] **TASK-071**: Add tests for retention endpoints
- [ ] **TASK-072**: Add tests for snapshot/promotion endpoints
- [ ] **TASK-073**: Add tests for events/SSE streaming
- [ ] **TASK-074**: Add tests for Dragonfly status endpoints

---

## P2 — Quality Improvements

- [ ] **TASK-080**: Add OpenAPI tags to all routers for grouped API documentation
- [ ] **TASK-081**: Add Pydantic request models for endpoints currently using raw dict params
- [ ] **TASK-082**: Document the `__init__.py` module shadowing gotcha (or fix it)
