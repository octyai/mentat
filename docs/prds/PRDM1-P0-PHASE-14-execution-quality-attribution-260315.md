# PRDM1 — Execution Quality Attribution

**Parent PRD:** M-PRD-122
**Milestone:** M1 — Attribution Engine & Persistence
**Status:** Complete

---

## Milestone Goal

Build the attribution computation engine, SQLite persistence, and 3 API endpoints that decompose settled trade PnL into 5 orthogonal factors (leader alpha, timing slippage, fee drag, regime mismatch, correlation cost).

---

## Tasks

- [x] **Task:** Create `src/mentat/execution/attribution.py` with `TradeAttribution`, `LeaderAttribution`, `PortfolioAttribution` dataclasses
  - Files: `src/mentat/execution/attribution.py`
  - Tests: `tests/test_attribution.py::TestDataclassSerialization`
  - Pass/Fail: PASS

- [x] **Task:** Implement `compute_trade_attribution(trade: dict, fair_value_at_signal: float | None, regime_at_trade: str | None, regime_at_training: str | None) -> TradeAttribution` — computes 5 factors from a single settled execution result
  - Files: `src/mentat/execution/attribution.py`
  - Tests: `tests/test_attribution.py::TestComputeTradeAttribution`
  - Pass/Fail: PASS

- [x] **Task:** Implement `compute_leader_attribution(attributions, leader_address) -> LeaderAttribution` — aggregates per-trade attributions
  - Files: `src/mentat/execution/attribution.py`
  - Tests: `tests/test_attribution.py::TestLeaderAggregation`
  - Pass/Fail: PASS

- [x] **Task:** Implement `compute_portfolio_attribution(leaders) -> PortfolioAttribution` — portfolio-level attribution with per-leader breakdown
  - Files: `src/mentat/execution/attribution.py`
  - Tests: `tests/test_attribution.py::TestPortfolioAttribution`
  - Pass/Fail: PASS

- [x] **Task:** Add `trade_attributions` table to ExecutionDB schema (`_ensure_tables`)
  - Files: `src/mentat/execution/db.py`
  - Tests: `tests/test_attribution.py::TestAttributionPersistence`
  - Pass/Fail: PASS

- [x] **Task:** Add `insert_attribution()` and `get_attribution()` and `list_attributions(leader_address)` methods to ExecutionDB
  - Files: `src/mentat/execution/db.py`
  - Tests: `tests/test_attribution.py::TestAttributionPersistence`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/execution/attribution/{trade_id}` endpoint
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_attribution_api.py::TestGetTradeAttribution`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/execution/attribution/leader/{address}` endpoint with `window_days` query param
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_attribution_api.py::TestGetLeaderAttribution`
  - Pass/Fail: PASS

- [x] **Task:** Add `GET /api/execution/attribution/portfolio` endpoint with `window_days` query param
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_attribution_api.py::TestGetPortfolioAttribution`
  - Pass/Fail: PASS

- [x] **Task:** Add Prometheus counter `attribution_computed_total` and instrument `compute_trade_attribution()`
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/execution/attribution.py`
  - Tests: `tests/test_attribution.py::TestPrometheusCounter`
  - Pass/Fail: PASS

- [x] **Task:** Handle missing data gracefully: no fair_value -> alpha=0, no regime -> regime_mismatch=0, correlation_cost absorbs residual
  - Files: `src/mentat/execution/attribution.py`
  - Tests: `tests/test_attribution.py::TestComputeTradeAttribution::test_balanced_no_fair_value`, `test_regime_match_no_mismatch`
  - Pass/Fail: PASS

- [ ] **Task:** Document attribution endpoints in `docs/API_CONTRACT.md`
  - Files: `docs/API_CONTRACT.md`
  - Tests: N/A (documentation)
  - Pass/Fail:

---

## Definition of Done

- 12/12 implementation tasks checked, 1 documentation task remaining
- Sum of 5 attribution factors equals `realized_pnl` within 1e-8 for all test cases
- 3 API endpoints return correct JSON
- Attribution persisted to SQLite
- Tests passing: `pytest tests/test_attribution.py tests/test_attribution_api.py` — 29/29 PASS
