# PRD — Regime-Aware Position Sizing

**Doc ID:** M-PRD-116
**Priority:** P0
**Phase scope:** Phase 12 — Track D (Backtesting)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement regime-aware position sizing with per-regime multipliers, drawdown throttle, regime-conditioned Kelly criterion, and volatility-forecast blending for adaptive position management across market regimes.

---

## Context

Phase 8 introduced regime detection (trending, mean-reverting, volatile, calm). Position sizing has been regime-agnostic: Kelly fraction applied uniformly regardless of detected regime. This leads to oversizing in volatile regimes and undersizing in calm trending regimes. Regime-aware sizing adapts position sizes based on current regime characteristics.

The `src/mentat/backtest/regime_sizing.py` module implements the RegimeAwarePositionSizer with all sizing strategies.

---

## Phase Scope

1. **Per-regime multipliers:** Configurable scaling factors per regime (trending=1.2, mean_reverting=1.0, volatile=0.5, calm=1.1); applied to base Kelly fraction
2. **Drawdown throttle:** Reduce position size linearly as drawdown increases; at max_drawdown_pct, reduce to floor_fraction; configurable threshold and floor
3. **Regime Kelly:** Compute Kelly criterion using regime-specific win rate and payoff ratio; separate Kelly estimates per regime
4. **Volatility-forecast blending:** Blend realized vol with forecasted vol (EWMA); use blended vol for position sizing denominator; configurable blend_alpha

---

## Non-goals

- No cross-asset regime sizing (single asset per sizer instance)
- No machine learning for regime multiplier optimization (manual configuration)
- No intraday regime switching (regime updated per bar/candle)

---

## Interfaces / Contracts

**RegimeAwarePositionSizer API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| configure | `configure(regime_multipliers, drawdown_config, vol_config) -> None` | Set sizing parameters |
| compute_size | `compute_size(regime, kelly_fraction, current_drawdown, vol_realized, vol_forecast) -> float` | Compute regime-aware position size |
| get_regime_kelly | `get_regime_kelly(regime, win_rate, payoff_ratio) -> float` | Regime-conditioned Kelly |

**Regime multiplier defaults:**

| Regime | Multiplier | Rationale |
|--------|-----------|-----------|
| trending | 1.2 | Higher conviction in trend-following |
| mean_reverting | 1.0 | Neutral sizing |
| volatile | 0.5 | Reduce exposure in high-vol |
| calm | 1.1 | Slightly increase in low-vol trending |

---

## Acceptance Criteria

- Per-regime multipliers correctly scale Kelly fraction by detected regime
- Drawdown throttle reduces position size linearly from threshold to floor
- Regime Kelly computes separate Kelly estimates using regime-specific statistics
- Vol-forecast blending produces correct weighted average of realized and forecasted vol
- Position size never exceeds 1.0 (full allocation) or goes below floor_fraction
- Unit tests for each sizing component with synthetic regime scenarios
- Integration test: backtest with regime switching; verify position sizes adjust per regime
- Backtest shows improved risk-adjusted returns vs. regime-agnostic sizing

---

## Risks

| Risk | Mitigation |
|------|------------|
| Regime detection lag causes sizing to use stale regime | Use regime probability weighting instead of hard classification |
| Drawdown throttle too aggressive, misses recovery trades | Configurable floor (default 0.1); backtest sensitivity analysis |
| Vol forecast diverges from realized vol | Blend alpha limits forecast influence; cap blend at 0.7 |

---

## Cross-Repo Work Items

- `[repo: mentat]` Regime-aware position sizer in src/mentat/backtest/regime_sizing.py
- `[repo: crank]` Consume regime-aware sizing from Mentat API (if integrated into trading loop)
