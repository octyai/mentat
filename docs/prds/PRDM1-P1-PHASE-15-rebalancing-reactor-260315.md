# PRDM1 — Rebalancing Reactor (Event-Driven)

**Parent PRD:** M-PRD-127
**Milestone:** M1 — Event-Driven Rebalance Engine
**Status:** Complete (18 tests passing)

---

## Milestone Goal

Implement `RebalancingReactor` class subscribing to 5 event types (regime change, drift alert, new leader, settled trade, wallet intel), enforce cooldown between rebalances, prioritize triggers, compute and audit all rebalance decisions to SQLite, publish 2 new event types, expose 3 API endpoints, and emit Prometheus metrics for monitoring.

---

## Tasks

- [ ] **Task:** Create `RebalancingReactor` class in `src/mentat/core/rebalancing.py` with event subscriptions and cooldown state machine
  - Files: `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestReactorInit`
  - Pass/Fail:

- [ ] **Task:** Implement event handlers for 5 event types: `CRANK_REGIME_CHANGED`, `DRIFT_ALERT`, `LEADER_DISCOVERED`, `TRADE_SETTLED`, `CRANK_WALLET_INTEL`
  - Files: `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestEventHandlers`
  - Pass/Fail:

- [ ] **Task:** Implement priority queue for triggers with severity levels (1=regime_change, 4=settled_trade); triggers dequeued and processed in order
  - Files: `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestTriggerPriority`
  - Pass/Fail:

- [ ] **Task:** Implement cooldown logic: minimum configurable time (default 300s) between rebalances; skip triggers during cooldown; log rationale
  - Files: `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestCooldown`
  - Pass/Fail:

- [ ] **Task:** Implement `async process_triggers()` main loop: dequeue trigger, check cooldown, call portfolio builder, compute weight deltas, make decision
  - Files: `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestProcessTriggers`
  - Pass/Fail:

- [ ] **Task:** Create SQLite table `rebalance_decisions` recording all rebalance decisions: trigger, decision outcome, weight deltas, rationale; implement insert/query in ExecutionDB
  - Files: `src/mentat/execution/db.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestAuditPersistence`
  - Pass/Fail:

- [ ] **Task:** Define new `REBALANCE_TRIGGERED` EventType in `src/mentat/core/event_types.py` and emit on Dragonfly when rebalance starts
  - Files: `src/mentat/core/event_types.py`, `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestRebalanceTriggeredEvent`
  - Pass/Fail:

- [ ] **Task:** Define new `REBALANCE_COMPLETED` EventType and emit when optimization finishes; include new allocation JSON and weight deltas
  - Files: `src/mentat/core/event_types.py`, `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestRebalanceCompletedEvent`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/rebalancing/status` endpoint returning `RebalancingReactorStatus` JSON (cooldown state, pending triggers, last rebalance time)
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_rebalancing_api.py::TestStatusEndpoint`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/rebalancing/history` endpoint with pagination (limit, offset, trigger_type filter); returns `list[RebalanceDecision]` JSON
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_rebalancing_api.py::TestHistoryEndpoint`
  - Pass/Fail:

- [ ] **Task:** Add `POST /api/rebalancing/configure` endpoint updating reactor config (cooldown_seconds, enabled, trigger_thresholds)
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_rebalancing_api.py::TestConfigureEndpoint`
  - Pass/Fail:

- [ ] **Task:** Add Prometheus counter `mentat_rebalance_total` incremented per trigger type (with label `trigger=regime_change|drift_alert|...`)
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestPrometheusCounters`
  - Pass/Fail:

- [ ] **Task:** Add Prometheus counter `mentat_rebalance_cooldown_skipped_total` incremented on each skipped trigger due to cooldown
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/core/rebalancing.py`
  - Tests: `tests/test_rebalancing_reactor.py::TestPrometheusCounters`
  - Pass/Fail:

---

## Definition of Done

- 13/13 implementation tasks checked
- `RebalancingReactor` subscribes to 5 event types; handlers tested
- Trigger priority queue respects severity ordering
- Cooldown enforced; skip reasons logged
- Rebalance decisions persisted to SQLite; auditable
- 2 new EventTypes defined; events published to Dragonfly
- 3 API endpoints functional: status, history, configure
- Prometheus counters incremented correctly
- Configuration respected: `enabled`, `cooldown_seconds`, `trigger_thresholds`, `auto_execute`
- Error handling: optimization failures wrapped in try-except; errors logged and recorded in decision audit
- Tests passing: `pytest tests/test_rebalancing_reactor.py tests/test_rebalancing_api.py` — all PASS
