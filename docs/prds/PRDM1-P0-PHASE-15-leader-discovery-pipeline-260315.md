# PRDM1 — Leader Discovery Pipeline (Automated)

**Parent PRD:** M-PRD-126
**Milestone:** M1 — Discovery Scheduler & Event Bus Integration
**Status:** Complete (12 tests passing)

---

## Milestone Goal

Wire the existing multi-venue crawlers (`crawler.py`) into Mentat's scheduler as an automated job, aggregate results across venues, auto-initialize reputation for new leaders, publish `LEADER_DISCOVERED` events to the event bus, and expose 3 API endpoints for manual triggers, status queries, and candidate listing.

---

## Tasks

- [ ] **Task:** Define new `LEADER_DISCOVERED` EventType in `src/mentat/core/event_types.py` with schema (leader_address, venue, quality_score, discovered_at_ms, source)
  - Files: `src/mentat/core/event_types.py`
  - Tests: `tests/test_event_types.py::TestLeaderDiscoveredEvent`
  - Pass/Fail:

- [ ] **Task:** Create scheduler job `leader_discovery` in `src/mentat/core/scheduler.py` with configurable interval (default 3600s)
  - Files: `src/mentat/core/scheduler.py`
  - Tests: `tests/test_discovery_scheduler.py::TestJobRegistration`
  - Pass/Fail:

- [ ] **Task:** Implement `crawl_all_venues()` async function aggregating results from all registered venue crawlers; deduplication by (leader_address, venue)
  - Files: `src/mentat/core/discovery.py`
  - Tests: `tests/test_discovery.py::TestCrawlAllVenues`
  - Pass/Fail:

- [ ] **Task:** Implement automatic reputation initialization for new leaders discovered; create EWMA state with initial win_rate=0.5
  - Files: `src/mentat/core/discovery.py`, `src/mentat/polymarket/leader_quality.py`
  - Tests: `tests/test_discovery.py::TestAutoReputationInit`
  - Pass/Fail:

- [ ] **Task:** Add `POST /api/discovery/scan` endpoint for manual discovery trigger; returns `DiscoveryStatus` with results
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_discovery_api.py::TestManualScan`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/discovery/status` endpoint returning current discovery pipeline status
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_discovery_api.py::TestDiscoveryStatus`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/discovery/candidates` endpoint listing recent discovered leaders with pagination (query params: limit, offset, venue)
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_discovery_api.py::TestDiscoveryCandidates`
  - Pass/Fail:

- [ ] **Task:** Integrate discovery job to publish `LEADER_DISCOVERED` events on Dragonfly event bus for each new leader; include confidence threshold check
  - Files: `src/mentat/core/discovery.py`, `src/mentat/api/dragonfly_subscriber.py`
  - Tests: `tests/test_discovery.py::TestEventPublishing`
  - Pass/Fail:

- [ ] **Task:** Create SQLite tables `discovered_leaders` and `discovery_run_log` for audit trail; implement insert/query methods in ExecutionDB
  - Files: `src/mentat/execution/db.py`
  - Tests: `tests/test_discovery.py::TestAuditPersistence`
  - Pass/Fail:

- [ ] **Task:** Add Prometheus counters `mentat_discovery_candidates_total` and `mentat_discovery_new_leaders_total`; update on each discovery run
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/core/discovery.py`
  - Tests: `tests/test_discovery.py::TestPrometheusMetrics`
  - Pass/Fail:

---

## Definition of Done

- 10/10 implementation tasks checked
- Scheduler job registers on startup; interval configurable
- Crawlers aggregated across venues; deduplication working
- New leaders auto-initialized in reputation engine
- `LEADER_DISCOVERED` events published to Dragonfly; no duplicates
- 3 API endpoints functional and return correct JSON
- Discovery audit trail persisted to SQLite
- Prometheus counters incremented on each run
- Configuration respected: `discovery.enabled`, `interval_seconds`, venue toggles, `min_discovery_confidence`
- Tests passing: `pytest tests/test_discovery.py tests/test_discovery_api.py` — all PASS
