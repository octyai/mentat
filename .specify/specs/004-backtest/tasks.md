# Tasks: 004-backtest

## Review Backfilled Spec

- [ ] **TASK-004-001**: Review 13 user stories for accuracy — confirm all modes reflect intended behavior, not just current implementation. Pay special attention to friction multipliers (0.20/0.70/1.0 for latency decay) and threshold values.
- [ ] **TASK-004-002**: Verify Crank parity claims — confirm Sharpe, Sortino, and max_drawdown formulas match Crank's backtest_engine.rs exactly. Cross-reference with parity test in `examples/backtest_parity_metrics.py`.
- [ ] **TASK-004-003**: Verify copy-trading friction defaults are intentionally off — confirm gate_rejection_rate=0.0, latency_decay_enabled=False, regime_sizing_enabled=False, drawdown_throttle_enabled=False are correct production defaults.
- [ ] **TASK-004-004**: Review whether "other" residual factor in copy-trading attribution is an acceptable simplification or should be decomposed further.
- [ ] **TASK-004-005**: Confirm block bootstrap block_length=5 default is appropriate for prediction market trade sequences.
- [ ] **TASK-004-006**: Mark spec status as "Draft" or "Approved" after review.

## Identified Gaps (from backfill analysis)

- [ ] **TASK-004-010**: **Missing test coverage for ruin.py** — no dedicated test file found. Risk-of-ruin analysis (analytic formula, block bootstrap, sizing bands, bundle builder) has no unit tests. Priority: P1 (directly feeds position sizing decisions).
- [ ] **TASK-004-011**: **Missing test coverage for convexity.py** — no dedicated test file found. Gamma proxy, tail metrics, crisis alpha, and bundle builder have no unit tests. Priority: P2.
- [ ] **TASK-004-012**: **Missing test coverage for cross_venue.py** — no dedicated test file found. Venue evaluation, staleness sensitivity, and bundle builder have no unit tests. Priority: P2.
- [ ] **TASK-004-013**: **Missing test coverage for vol_transition.py** — no dedicated test file found. Transition model training, calibration, and bundle builder have no unit tests. Priority: P2.
- [ ] **TASK-004-014**: **Missing test coverage for regime_sizing.py** — no dedicated test file found. DrawdownThrottle, RegimePositionSizer, per-regime Kelly, and vol-forecast blending have no unit tests. Priority: P1 (directly controls live position sizing).
- [ ] **TASK-004-015**: **Missing test coverage for walk_forward.py** — no dedicated test file found. Walk-forward optimization, window splitting, parameter stability, and consistency ratio have no unit tests. Priority: P1.
- [ ] **TASK-004-016**: **Missing test coverage for ab_test.py / ab_stats.py** — no dedicated test file found. Paired t-test, bootstrap CI, Cohen's d, and recommendation logic have no unit tests. Priority: P1 (feeds promotion decisions).
- [ ] **TASK-004-017**: **Missing test coverage for monte_carlo.py** — no dedicated test file found. Bootstrap resampling, percentile computation, and seed reproducibility have no unit tests. Priority: P2.
- [ ] **TASK-004-018**: **API routes test gap** — `test_copy_trading_backtest.py` covers the copy-trading endpoint, but no tests exist for the other 15+ backtest API endpoints (run, ml/run, walk-forward, portfolio, regime-sizing, parameter search). Priority: P1.
- [ ] **TASK-004-019**: **No Prometheus metrics** — the backtest module has no Prometheus counters for monitoring (backtest runs, durations, failures). Consider adding `BACKTEST_RUNS` and `BACKTEST_DURATION_SECONDS` counters. Priority: P3.

## Cross-Spec Dependencies

- [ ] **TASK-004-020**: Validate BacktestResult schema parity with Crank — any field additions in Crank must be reflected here. Cross-reference `backtest_engine.rs` in Crank repo.
- [ ] **TASK-004-021**: Ensure export bundle types (RUIN, CONVEXITY, CROSS_VENUE, VOL_TRANSITION, PORTFOLIO_BACKTEST) are defined in export/artifact_schema.py (Spec 005 dependency).
- [ ] **TASK-004-022**: retrain_executor.py (Spec 003) calls backtest as validation gate — ensure backtest failures properly propagate to retraining status.
