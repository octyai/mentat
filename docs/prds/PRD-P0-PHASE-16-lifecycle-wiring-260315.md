# PRD: Lifecycle Wiring

**ID:** M-PRD-128
**Priority:** P0
**Phase scope:** Phase 16 — Wave 1 (Track A)
**Status:** Complete
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Mentat's scheduler and rebalancing reactor are currently started manually via direct function calls in test environments. Production deployments require automatic startup of both components during application initialization, with configurable behavior via environment variables. The FastAPI application needs clear lifecycle integration points and REST API controls for stopping/restarting these long-lived background tasks.

This PRD adds automatic scheduler and reactor initialization in the FastAPI lifespan context manager, configurable env vars to enable/disable each component, and new REST endpoints to control reactor state (start/stop).

### Existing infrastructure used

- `Scheduler` (`src/mentat/scheduler/scheduler.py`) — manages background jobs, exposes `start()` and `stop()`
- `RebalancingReactor` (`src/mentat/polymarket/rebalancing_reactor.py`) — event-driven rebalancing, exposes `start()` and `stop()`
- `FastAPI` lifespan context manager (`src/mentat/api/lifespan.py`) — runs on app startup/shutdown
- `DragonflyMessageBus` (Phase 12 integration) — reactor consumes rebalance trigger events

---

## Phase Scope

Wire scheduler and reactor to FastAPI lifespan, with configurable startup behavior and REST control endpoints.

### Key changes

| Component | Change |
|-----------|--------|
| **lifespan.py** | Add scheduler and reactor auto-start in `@asynccontextmanager` lifespan; check env vars before starting; log startup/shutdown |
| **Environment variables** | `MENTAT_AUTO_SCHEDULER=true/false` (default: true); `MENTAT_AUTO_REACTOR=true/false` (default: true); `MENTAT_SCHED_DISCOVERY_SCAN_SECONDS=3600` (default: 3600) |
| **Reactor control endpoints** | `POST /api/reactor/start` (starts reactor if not running); `POST /api/reactor/stop` (stops reactor gracefully); `GET /api/reactor/status` (returns state: running/stopped) |
| **Scheduler discovery scan** | Discovery scan job registered with configurable interval via env var |
| **Prometheus metrics** | `mentat_scheduler_started` counter, `mentat_reactor_started` counter |

### Data contracts

```python
@dataclass
class ReactorStatus:
    """Reactor lifecycle state."""
    is_running: bool
    started_at_ms: int | None  # epoch ms when started
    uptime_seconds: float | None
    events_processed: int
    last_rebalance_at_ms: int | None

@dataclass
class SchedulerStatus:
    """Scheduler lifecycle state."""
    is_running: bool
    started_at_ms: int | None  # epoch ms when started
    jobs_registered: int
    discovery_scan_interval_seconds: int
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/reactor/status` | Returns `ReactorStatus` JSON |
| `POST` | `/api/reactor/start` | Starts reactor if stopped; returns `ReactorStatus` with is_running=true |
| `POST` | `/api/reactor/stop` | Gracefully stops reactor; returns `ReactorStatus` with is_running=false |
| `GET` | `/api/scheduler/status` | Returns `SchedulerStatus` JSON |

### Environment variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MENTAT_AUTO_SCHEDULER` | bool | `true` | Auto-start scheduler on app startup |
| `MENTAT_AUTO_REACTOR` | bool | `true` | Auto-start reactor on app startup |
| `MENTAT_SCHED_DISCOVERY_SCAN_SECONDS` | int | `3600` | Discovery scan job interval (seconds) |

### Lifespan integration

```python
# In src/mentat/api/lifespan.py
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage scheduler and reactor lifecycle."""
    # Startup
    auto_scheduler = os.getenv('MENTAT_AUTO_SCHEDULER', 'true').lower() == 'true'
    auto_reactor = os.getenv('MENTAT_AUTO_REACTOR', 'true').lower() == 'true'
    scan_interval = int(os.getenv('MENTAT_SCHED_DISCOVERY_SCAN_SECONDS', '3600'))

    if auto_scheduler:
        scheduler.register_job('discovery_scan', interval_seconds=scan_interval)
        await scheduler.start()
        logger.info('Scheduler started with discovery_scan interval=%d seconds', scan_interval)
        metrics.increment('mentat_scheduler_started')

    if auto_reactor:
        await reactor.start()
        logger.info('Rebalancing reactor started')
        metrics.increment('mentat_reactor_started')

    yield

    # Shutdown
    if auto_reactor:
        await reactor.stop()
        logger.info('Rebalancing reactor stopped')

    if auto_scheduler:
        await scheduler.stop()
        logger.info('Scheduler stopped')
```

---

## Non-goals

- Configuration file support (env vars only for Phase 16)
- Reactor failover/redundancy (single instance)
- Scheduler job persistence across restarts (jobs re-registered on startup)
- Metrics dashboard UI (raw Prometheus endpoints only)

---

## Acceptance Criteria

- Lifespan context manager in `src/mentat/api/lifespan.py` auto-starts scheduler and reactor based on env vars
- Discovery scan job registered with configurable interval; default 3600 seconds
- Scheduler and reactor gracefully start/stop; no deadlocks or hanging tasks
- `GET /api/reactor/status` returns correct `ReactorStatus` JSON
- `POST /api/reactor/start` starts stopped reactor; idempotent (starting already-running reactor is no-op)
- `POST /api/reactor/stop` stops running reactor gracefully
- `GET /api/scheduler/status` returns correct `SchedulerStatus` JSON
- Prometheus counters `mentat_scheduler_started` and `mentat_reactor_started` incremented on startup
- Unit tests cover: env var parsing, lifespan startup/shutdown, reactor start/stop APIs, idempotency
- Integration tests cover: full app startup with scheduler and reactor; graceful shutdown

---

## Risks

| Risk | Mitigation |
|------|------------|
| Scheduler discovery scan blocks reactor startup | Run both in parallel; use asyncio.gather() |
| Reactor stops unexpectedly on event bus error | Add circuit breaker and auto-reconnect; log error, emit metric |
| Env vars not read correctly; default behavior unexpected | Document env vars in README; log actual values on startup |
| Multiple app instances start duplicate schedulers/reactors | Document single-instance deployment constraint; add warning log if detected |

---

## Cross-Repo Work Items

None — lifecycle wiring is internal to Mentat.

---

## Dependencies

- Phase 12 (Scheduler): scheduler module and lifecycle must be available
- Phase 15 (Rebalancing Reactor): reactor module must be available
