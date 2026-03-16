# PRDM1 — Lifecycle Wiring

**Parent PRD:** M-PRD-128
**Milestone:** M1 — Scheduler & Reactor Auto-Start
**Status:** Complete (4 tests passing)

---

## Milestone Goal

Wire scheduler and rebalancing reactor to FastAPI lifespan context manager, enabling automatic startup via configurable environment variables and REST control endpoints for reactor state management.

---

## Tasks

- [x] **Task:** Add env var parsing in `src/mentat/api/lifespan.py`: read `MENTAT_AUTO_SCHEDULER`, `MENTAT_AUTO_REACTOR`, `MENTAT_SCHED_DISCOVERY_SCAN_SECONDS`
  - Files: `src/mentat/api/lifespan.py`
  - Tests: `tests/test_portfolio_tracker.py::TestLifecycleWiring::test_env_var_parsing`
  - Pass/Fail: PASS

- [x] **Task:** Implement `lifespan()` async context manager in `src/mentat/api/lifespan.py` with startup logic for scheduler and reactor
  - Files: `src/mentat/api/lifespan.py`
  - Tests: `tests/test_portfolio_tracker.py::TestLifecycleWiring::test_scheduler_startup`
  - Pass/Fail: PASS

- [x] **Task:** Implement graceful shutdown logic in lifespan context manager; stop reactor then scheduler on app shutdown
  - Files: `src/mentat/api/lifespan.py`
  - Tests: `tests/test_portfolio_tracker.py::TestLifecycleWiring::test_reactor_shutdown`
  - Pass/Fail: PASS

- [x] **Task:** Register discovery scan job with scheduler on startup; configurable interval via env var (default 3600 seconds)
  - Files: `src/mentat/api/lifespan.py`, `src/mentat/api/scheduler.py`
  - Tests: `tests/test_portfolio_tracker.py::TestLifecycleWiring::test_discovery_scan_registration`
  - Pass/Fail: PASS

- [x] **Task:** Add `POST /api/reactor/start` endpoint; starts reactor if stopped; idempotent
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_portfolio_tracker.py::TestRebalancingStartStopAPI::test_reactor_start_endpoint`
  - Pass/Fail: PASS

- [x] **Task:** Add `POST /api/reactor/stop` endpoint; stops reactor gracefully; returns status
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_portfolio_tracker.py::TestRebalancingStartStopAPI::test_reactor_stop_endpoint`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/reactor/status` endpoint; returns `ReactorStatus` with is_running, started_at_ms, uptime, events_processed, last_rebalance_at_ms
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_portfolio_tracker.py::TestRebalancingStartStopAPI::test_reactor_status_endpoint`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/scheduler/status` endpoint; returns `SchedulerStatus` with is_running, started_at_ms, jobs_registered, discovery_scan_interval_seconds
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_portfolio_tracker.py::TestRebalancingStartStopAPI::test_scheduler_status_endpoint`
  - Pass/Fail: PASS

---

## Definition of Done

- 8/8 implementation tasks checked
- Env vars parsed correctly; defaults applied
- Scheduler and reactor auto-start on app startup when env vars enable them
- Discovery scan job registered with configurable interval
- Graceful shutdown: reactor stops first, then scheduler; no deadlocks
- Reactor control endpoints functional: start, stop, status
- Scheduler status endpoint returns correct state
- Tests passing: `pytest tests/test_portfolio_tracker.py::TestLifecycleWiring tests/test_portfolio_tracker.py::TestRebalancingStartStopAPI` — all PASS
