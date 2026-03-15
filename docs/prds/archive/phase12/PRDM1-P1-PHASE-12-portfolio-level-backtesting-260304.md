# PRDM1 — Portfolio-Level Backtesting: Multi-Strategy Allocation & Attribution

**PRD:** `PRD-P1-PHASE-12-portfolio-level-backtesting-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers multi-strategy portfolio backtesting with equal weight, risk parity, and mean-variance allocation methods, return attribution analysis, and portfolio-level performance metrics.

---

## Milestone Goal

Enable portfolio-level evaluation of multiple strategies with allocation optimization. Equal weight, risk parity, and mean-variance allocation methods with return attribution analysis. Portfolio metrics (Sharpe, Sortino, max drawdown, Calmar) demonstrate diversification benefit.

---

## Tasks

- [x] T1: Implement multi-strategy runner
  - Files: `src/mentat/backtest/portfolio.py`
  - Tests: Multiple strategies executed; equity curves collected correctly
  - Pass/Fail: Pass

- [x] T2: Implement equal weight allocation
  - Files: `src/mentat/backtest/portfolio.py`
  - Tests: 1/N weights; sum to 1.0; daily rebalancing
  - Pass/Fail: Pass

- [x] T3: Implement risk parity allocation
  - Files: `src/mentat/backtest/portfolio.py`
  - Tests: Risk contribution equalized across strategies (within 5% tolerance)
  - Pass/Fail: Pass

- [x] T4: Implement mean-variance allocation
  - Files: `src/mentat/backtest/portfolio.py`
  - Tests: Weights maximize in-sample Sharpe; constraints respected (no leverage, min/max)
  - Pass/Fail: Pass

- [x] T5: Implement return attribution analysis
  - Files: `src/mentat/backtest/attribution.py`
  - Tests: Portfolio return decomposed into strategy contributions; contributions sum to total
  - Pass/Fail: Pass

- [x] T6: Implement portfolio-level metrics
  - Files: `src/mentat/backtest/portfolio.py`
  - Tests: Sharpe, Sortino, max drawdown, Calmar, correlation matrix computed correctly
  - Pass/Fail: Pass

- [x] T7: Unit tests with synthetic multi-strategy data
  - Files: `tests/test_portfolio_backtest.py`
  - Tests: 3-5 strategies; all allocation methods; metric validation
  - Pass/Fail: Pass

- [x] T8: Integration test demonstrating diversification benefit
  - Files: `tests/test_portfolio_backtest.py`
  - Tests: Portfolio Sharpe > average strategy Sharpe with risk parity allocation
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: Portfolio metrics and attribution report logged
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/backtest/portfolio.py` | PortfolioBacktester with allocation methods |
| `src/mentat/backtest/attribution.py` | Return attribution analysis |
| `tests/test_portfolio_backtest.py` | Unit and integration tests |
