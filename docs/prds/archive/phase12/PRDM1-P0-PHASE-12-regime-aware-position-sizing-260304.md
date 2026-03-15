# PRDM1 — Regime-Aware Position Sizing: Adaptive Sizing Across Regimes

**PRD:** `PRD-P0-PHASE-12-regime-aware-position-sizing-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers per-regime position sizing multipliers, drawdown throttle, regime-conditioned Kelly criterion, and volatility-forecast blending for adaptive position management.

---

## Milestone Goal

Adapt position sizes based on detected market regime. Per-regime multipliers scale Kelly fraction; drawdown throttle reduces exposure during losses; regime Kelly computes regime-specific optimal sizing; vol-forecast blending incorporates forward-looking vol estimates.

---

## Tasks

- [x] T1: Implement per-regime multipliers
  - Files: `src/mentat/backtest/regime_sizing.py`
  - Tests: Correct scaling (trending=1.2, mean_reverting=1.0, volatile=0.5, calm=1.1)
  - Pass/Fail: Pass

- [x] T2: Implement drawdown throttle
  - Files: `src/mentat/backtest/regime_sizing.py`
  - Tests: Position size reduces linearly from threshold to floor; floor respected
  - Pass/Fail: Pass

- [x] T3: Implement regime-conditioned Kelly criterion
  - Files: `src/mentat/backtest/regime_sizing.py`
  - Tests: Separate Kelly estimates per regime using regime-specific statistics
  - Pass/Fail: Pass

- [x] T4: Implement volatility-forecast blending
  - Files: `src/mentat/backtest/regime_sizing.py`
  - Tests: Correct weighted average of realized and forecasted vol; blend_alpha respected
  - Pass/Fail: Pass

- [x] T5: Implement position size bounds (floor and ceiling)
  - Files: `src/mentat/backtest/regime_sizing.py`
  - Tests: Size never exceeds 1.0 or goes below floor_fraction
  - Pass/Fail: Pass

- [x] T6: Unit tests for each sizing component
  - Files: `tests/test_regime_sizing.py`
  - Tests: Synthetic regime scenarios; boundary conditions; edge cases
  - Pass/Fail: Pass

- [x] T7: Integration test with backtest
  - Files: `tests/test_regime_sizing.py`
  - Tests: Backtest with regime switching; position sizes adjust correctly per regime
  - Pass/Fail: Pass

- [x] T8: Performance comparison vs. regime-agnostic sizing
  - Files: `tests/test_regime_sizing.py`
  - Tests: Regime-aware sizing shows improved risk-adjusted returns
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: Backtest comparison metrics logged
- [x] export + ingestion validation: N/A (sizing logic, not model export)
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/backtest/regime_sizing.py` | RegimeAwarePositionSizer with all sizing strategies |
| `tests/test_regime_sizing.py` | Unit and integration tests |
