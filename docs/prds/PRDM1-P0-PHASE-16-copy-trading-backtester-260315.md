# PRDM1 — Copy-Trading Portfolio Backtester

**Parent PRD:** M-PRD-129
**Milestone:** M1 — Backtest Engine with Attribution
**Status:** Complete (19 tests passing)

---

## Milestone Goal

Build copy-trading backtester that replays historical leader trades, applies allocation methods and quality filters, enforces venue caps, simulates fees, and computes performance metrics with 5-factor attribution per leader.

---

## Tasks

- [x] **Task:** Create `LeaderTradeStream` class in `src/mentat/backtest/copy_trading.py` that iterates over historical leader trades ordered by timestamp
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestLeaderTradeStream::test_iterate_trades`
  - Pass/Fail: PASS

- [x] **Task:** Implement `CopyTradingBacktestConfig` dataclass with all config fields: leaders, allocation_method, quality_filter_threshold, venue/leader caps, rebalance_frequency_days
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestBacktestConfig::test_config_validation`
  - Pass/Fail: PASS

- [x] **Task:** Implement equal_weight allocation method: allocate 1/N to each non-filtered leader
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestAllocationMethods::test_equal_weight_allocation`
  - Pass/Fail: PASS

- [x] **Task:** Implement edge_weighted allocation method: allocate proportionally to leader edge_bps
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestAllocationMethods::test_edge_weighted_allocation`
  - Pass/Fail: PASS

- [x] **Task:** Implement quality_weighted allocation method: allocate proportionally to quality_score
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestAllocationMethods::test_quality_weighted_allocation`
  - Pass/Fail: PASS

- [x] **Task:** Implement quality filter logic: exclude leaders with quality_score < threshold; zero allocation for filtered leaders
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestQualityFilter::test_quality_filter_exclusion`
  - Pass/Fail: PASS

- [x] **Task:** Implement venue cap enforcement: ensure no venue exceeds max_weight_per_venue; rebalance allocations if needed
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestVenueCaps::test_venue_cap_enforcement`
  - Pass/Fail: PASS

- [x] **Task:** Implement per-leader cap enforcement: ensure no leader exceeds max_weight_per_leader
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestLeaderCaps::test_leader_cap_enforcement`
  - Pass/Fail: PASS

- [x] **Task:** Implement periodic rebalancing logic: rebalance portfolio at user-defined frequency (daily, weekly, monthly)
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestRebalancing::test_periodic_rebalancing`
  - Pass/Fail: PASS

- [x] **Task:** Implement fee simulation: deduct venue fees per trade and per venue's fee schedule from position returns
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestFeeSimulation::test_fee_deduction`
  - Pass/Fail: PASS

- [x] **Task:** Implement equity curve computation: track daily portfolio value throughout backtest
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestEquityCurve::test_equity_curve_computation`
  - Pass/Fail: PASS

- [x] **Task:** Implement Sharpe ratio calculation: E(R) / σ(R)
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestPerformanceMetrics::test_sharpe_ratio`
  - Pass/Fail: PASS

- [x] **Task:** Implement Sortino ratio calculation: E(R) / σ(downside only)
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestPerformanceMetrics::test_sortino_ratio`
  - Pass/Fail: PASS

- [x] **Task:** Implement Calmar ratio calculation: E(R) / max_drawdown
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestPerformanceMetrics::test_calmar_ratio`
  - Pass/Fail: PASS

- [x] **Task:** Implement max drawdown calculation: largest cumulative decline from peak to trough
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestPerformanceMetrics::test_max_drawdown`
  - Pass/Fail: PASS

- [x] **Task:** Implement win rate calculation: % of winning trades per leader and portfolio
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestPerformanceMetrics::test_win_rate`
  - Pass/Fail: PASS

- [x] **Task:** Implement 5-factor attribution per leader: leader_alpha, fee_drag, timing_slippage, correlation_cost, other; verify sums to total PnL
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestAttribution::test_five_factor_attribution`
  - Pass/Fail: PASS

- [x] **Task:** Create `CopyTradingBacktestResult` dataclass with all result fields: equity_curve, metrics, per_leader_attribution, rebalance_events
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestBacktestResult::test_result_serialization`
  - Pass/Fail: PASS

- [x] **Task:** Implement `run_copy_trading_backtest()` orchestrator function: accepts config, runs simulation, returns result
  - Files: `src/mentat/backtest/copy_trading.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestBacktestOrchestrator::test_end_to_end_backtest`
  - Pass/Fail: PASS

- [x] **Task:** Add `POST /api/backtest/copy-trading` endpoint accepting config, returning results with metrics and attribution
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_copy_trading_backtest.py::TestBacktestAPI::test_backtest_api_endpoint`
  - Pass/Fail: PASS

---

## Definition of Done

- 19/19 implementation tasks checked
- LeaderTradeStream iterates historical trades correctly
- CopyTradingBacktestConfig validates all fields
- Three allocation methods (equal_weight, edge_weighted, quality_weighted) functional and tested
- Quality filter excludes leaders below threshold
- Venue cap enforcement prevents over-concentration
- Leader cap enforcement prevents single-leader dominance
- Periodic rebalancing executes at configured frequency
- Fee simulation deducts fees correctly
- Equity curve tracks daily portfolio value accurately
- Sharpe, Sortino, Calmar, max drawdown all computed correctly
- Win rate calculated per leader and portfolio
- 5-factor attribution computed per leader; sums to total PnL
- POST /api/backtest/copy-trading endpoint functional
- Backtest completes in <5 seconds for 1-year backtest with 50 leaders
- Tests passing: `pytest tests/test_copy_trading_backtest.py` — all 19 PASS
