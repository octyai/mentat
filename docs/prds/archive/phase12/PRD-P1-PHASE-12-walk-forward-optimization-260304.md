# PRD — Walk-Forward Optimization

**Doc ID:** M-PRD-115
**Priority:** P1
**Phase scope:** Phase 12 — Track D (Backtesting)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement walk-forward optimization with anchored and sliding window modes, grid search over parameter space, out-of-sample (OOS) aggregation, consistency ratio calculation, and parameter stability analysis across windows.

---

## Context

Traditional backtesting uses a single train/test split, which overfits to specific market conditions. Walk-forward optimization (WFO) trains on expanding or sliding windows and tests on subsequent out-of-sample periods, providing a more realistic assessment of strategy performance. The `src/mentat/backtest/walk_forward.py` module implements the WalkForwardOptimizer.

---

## Phase Scope

1. **Anchored windows:** Training window starts from fixed date, expands forward; OOS window follows immediately
2. **Sliding windows:** Fixed-size training window slides forward; OOS window follows; configurable train/test ratio
3. **Grid search:** Enumerate parameter combinations within each window; select best parameters by Sharpe ratio on in-sample
4. **OOS aggregation:** Collect OOS results across all windows; compute aggregate Sharpe, max drawdown, win rate, PnL
5. **Consistency ratio:** Fraction of OOS windows that are profitable; ratio > 0.5 indicates robustness
6. **Parameter stability:** Track selected parameters across windows; compute stability score (low variance = stable)

---

## Non-goals

- No Bayesian optimization (grid search only for Phase 12)
- No combinatorial purging (simple temporal split)
- No multi-asset walk-forward (single asset per run)

---

## Interfaces / Contracts

**WalkForwardOptimizer API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| configure | `configure(mode, train_size, test_size, params_grid) -> None` | Set up WFO parameters |
| run | `run(data, strategy_fn) -> WFOResult` | Execute walk-forward optimization |
| summary | `summary(result) -> WFOSummary` | Aggregate OOS results |

**WFOResult schema:**

| Field | Type | Description |
|-------|------|-------------|
| windows | list[WindowResult] | Per-window results |
| consistency_ratio | float | Fraction of profitable OOS windows |
| aggregate_sharpe | float | OOS Sharpe ratio |
| aggregate_max_drawdown | float | Worst OOS drawdown |
| parameter_stability | dict[str, float] | Stability score per parameter |

---

## Acceptance Criteria

- Anchored mode: training window expands correctly; no data leakage between train/test
- Sliding mode: window slides forward with correct train/test ratio
- Grid search selects best parameters per window based on in-sample Sharpe
- OOS aggregation produces correct aggregate metrics across all windows
- Consistency ratio correctly computed (profitable windows / total windows)
- Parameter stability identifies unstable parameters (high variance across windows)
- Unit tests with synthetic trending/mean-reverting data; verify consistency ratio > 0.5 for trending strategy
- Integration test: run WFO on historical data; verify no future data leakage

---

## Risks

| Risk | Mitigation |
|------|------------|
| Grid search combinatorial explosion | Limit to 5 parameters x 5 values = 3125 combinations max |
| Small OOS windows have high variance in metrics | Minimum 30 OOS samples per window; warn if fewer |
| Walk-forward still overfits if parameter grid is data-mined | Document parameter selection rationale; use domain knowledge for grid |

---

## Cross-Repo Work Items

- `[repo: mentat]` Walk-forward optimizer in src/mentat/backtest/walk_forward.py
- `[repo: mentat]` Parameter stability analysis in src/mentat/backtest/walk_forward.py
