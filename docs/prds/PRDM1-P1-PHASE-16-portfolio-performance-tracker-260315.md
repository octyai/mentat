# PRDM1 — Portfolio Performance Tracker

**Parent PRD:** M-PRD-130
**Milestone:** M1 — Portfolio State Snapshots & History APIs
**Status:** Complete (12 tests passing)

---

## Milestone Goal

Implement portfolio state tracker that captures snapshots on optimize/rebalance events, computes weight stability metrics, and exposes historical portfolio data via REST APIs.

---

## Tasks

- [x] **Task:** Create `PortfolioSnapshot` dataclass in `src/mentat/polymarket/portfolio_tracker.py` with all fields: snapshot_id, timestamp_ms, total_value_usd, weights, venue_weights, volatility, sharpe, regime, trigger, trigger_reason
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioSnapshot::test_snapshot_creation`
  - Pass/Fail: PASS

- [x] **Task:** Create `WeightStability` dataclass with stability metrics: avg_weight_delta, max_weight_delta, turnover_pct, leaders_added, leaders_removed
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestWeightStability::test_stability_creation`
  - Pass/Fail: PASS

- [x] **Task:** Implement weight stability computation logic: compute delta from prior snapshot, calculate turnover, track leader additions/removals
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestWeightStability::test_stability_computation`
  - Pass/Fail: PASS

- [x] **Task:** Create SQLite schema for portfolio_snapshots and portfolio_weight_stability tables with proper indexing
  - Files: `src/mentat/execution/db.py`
  - Tests: `tests/test_portfolio_tracker.py::TestDatabaseSchema::test_portfolio_snapshots_schema`
  - Pass/Fail: PASS

- [x] **Task:** Implement `PortfolioTracker` singleton class that listens to OPTIMIZE_COMPLETED and REBALANCE_EXECUTED events
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioTracker::test_tracker_initialization`
  - Pass/Fail: PASS

- [x] **Task:** Implement event listener logic: capture portfolio state on optimize/rebalance, compute stability, persist to SQLite
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioTracker::test_event_snapshot_capture`
  - Pass/Fail: PASS

- [x] **Task:** Implement PortfolioSnapshot persistence to SQLite with full serialization of weights and venue_weights JSON
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioTracker::test_snapshot_persistence`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/portfolio/history?limit=100&offset=0` endpoint returning paginated snapshots in reverse chronological order
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioHistoryAPI::test_history_endpoint_pagination`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/portfolio/performance?start_ms=<>&end_ms=<>` endpoint returning aggregated metrics for time range
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioPerformanceAPI::test_performance_endpoint_aggregation`
  - Pass/Fail: PASS

- [x] **Task:** Implement `PortfolioPerformance` dataclass with aggregated metrics: avg_total_value, avg_volatility, avg_sharpe, total_rebalances, avg_turnover, weight_stability_trend
  - Files: `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPortfolioPerformance::test_performance_computation`
  - Pass/Fail: PASS

- [x] **Task:** Implement Prometheus gauge `mentat_portfolio_weight_stability` exported as latest stability score
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPrometheusMetrics::test_weight_stability_gauge`
  - Pass/Fail: PASS

- [x] **Task:** Implement Prometheus histogram `mentat_portfolio_turnover` tracking rebalance turnover percentages
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/polymarket/portfolio_tracker.py`
  - Tests: `tests/test_portfolio_tracker.py::TestPrometheusMetrics::test_turnover_histogram`
  - Pass/Fail: PASS

---

## Definition of Done

- 12/12 implementation tasks checked
- PortfolioSnapshot captures all state fields correctly
- WeightStability computes deltas, turnover, leader changes correctly
- SQLite schema created; snapshots persist and survive restart
- PortfolioTracker listens to events; captures snapshots on optimize/rebalance
- Snapshot persistence serializes weights correctly
- GET /api/portfolio/history returns paginated snapshots in reverse chronological order
- GET /api/portfolio/performance returns aggregated metrics for time range
- PortfolioPerformance computes avg values, rebalance count, stability trend
- Prometheus gauge and histogram metrics exported
- Tests passing: `pytest tests/test_portfolio_tracker.py` — all 12 PASS
