# PRD — Portfolio-Level Backtesting

**Doc ID:** M-PRD-117
**Priority:** P1
**Phase scope:** Phase 12 — Track D (Backtesting)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement portfolio-level backtesting with multi-strategy support, allocation methods (equal weight, risk parity, mean-variance), return attribution analysis, and portfolio-level performance metrics (Sharpe, Sortino, max drawdown, Calmar, correlation matrix).

---

## Context

Mentat backtesting has operated at the single-strategy level. Production deployment runs multiple strategies simultaneously across assets. Portfolio-level backtesting enables evaluation of strategy combinations, diversification benefits, and allocation optimization before deployment.

The `src/mentat/backtest/portfolio.py` module implements the PortfolioBacktester with allocation methods and attribution.

---

## Phase Scope

1. **Multi-strategy runner:** Execute multiple strategy backtests in parallel; collect per-strategy equity curves
2. **Equal weight allocation:** 1/N allocation across N strategies; daily rebalancing
3. **Risk parity allocation:** Allocate inversely proportional to strategy volatility; equalize risk contribution
4. **Mean-variance allocation:** Optimize weights for maximum Sharpe ratio subject to constraints (no leverage, min/max per strategy)
5. **Return attribution:** Decompose portfolio returns into strategy contributions; compute contribution to risk and return per strategy
6. **Portfolio metrics:** Compute portfolio-level Sharpe, Sortino, max drawdown, Calmar ratio, and inter-strategy correlation matrix

---

## Non-goals

- No transaction cost modeling at portfolio level (strategy-level only)
- No dynamic allocation switching (fixed allocation method per backtest)
- No factor-based attribution (strategy-based only)

---

## Interfaces / Contracts

**PortfolioBacktester API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| add_strategy | `add_strategy(name, equity_curve) -> None` | Register strategy results |
| allocate | `allocate(method) -> AllocationWeights` | Compute allocation weights |
| run | `run(allocation) -> PortfolioResult` | Compute portfolio equity curve |
| attribute | `attribute(result) -> Attribution` | Return attribution analysis |

**PortfolioResult schema:**

| Field | Type | Description |
|-------|------|-------------|
| equity_curve | ndarray | Portfolio equity over time |
| sharpe | float | Portfolio Sharpe ratio |
| sortino | float | Portfolio Sortino ratio |
| max_drawdown | float | Maximum drawdown |
| calmar | float | Calmar ratio |
| correlation_matrix | ndarray | Inter-strategy correlations |
| weights | dict[str, float] | Final allocation weights |

---

## Acceptance Criteria

- Multi-strategy runner executes strategies and collects equity curves correctly
- Equal weight produces 1/N allocation; weights sum to 1.0
- Risk parity equalizes risk contribution across strategies (within 5% tolerance)
- Mean-variance produces weights that maximize Sharpe on in-sample data
- Attribution correctly decomposes portfolio return into strategy contributions
- Portfolio metrics match manual calculation on synthetic data
- Unit tests for each allocation method with 3-5 strategy synthetic data
- Integration test: backtest 3 strategies, allocate with risk parity, verify diversification benefit (portfolio Sharpe > average strategy Sharpe)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Mean-variance optimization overfits to in-sample correlations | Use shrinkage estimator for covariance matrix; validate OOS |
| Risk parity assumes stable correlations | Recompute allocations monthly; use rolling window for vol estimates |
| Strategy equity curves have different frequencies | Resample all to daily before portfolio construction |

---

## Cross-Repo Work Items

- `[repo: mentat]` Portfolio backtester in src/mentat/backtest/portfolio.py
- `[repo: mentat]` Attribution analysis in src/mentat/backtest/attribution.py
