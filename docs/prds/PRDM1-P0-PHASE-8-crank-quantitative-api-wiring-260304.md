# PRDM1 — Quantitative API Wiring: Kelly, CVaR, Exec-Algo Integration

**PRD:** `PRD-P0-PHASE-8-crank-quantitative-api-wiring-260304.md`
**Status:** Planned
**Last updated:** 2026-03-04

> PRDM1 covers wiring three Mentat quantitative APIs into Crank's trading loop: Kelly criterion for position sizing, CVaR for risk limits, and optimal-split for order execution.

---

## Milestone Goal

Wire Kelly, CVaR, and optimal-split APIs into Crank's position sizing, risk management, and order execution modules with graceful fallbacks.

---

## Tasks

- [ ] T1: Kelly sizing integration — call `POST /api/kelly/sizing` before opening positions, use `kelly_fraction` as size multiplier with half-Kelly default
- [ ] T2: Kelly fallback — fixed fraction sizing when API unavailable, configurable default
- [ ] T3: CVaR gating — periodically call `POST /api/tail-risk/cvar` with recent returns, gate position sizes when CVaR exceeds threshold
- [ ] T4: CVaR critical halt — halt new position openings when CVaR exceeds critical threshold
- [ ] T5: CVaR caching — cache last known CVaR with TTL fallback when API unavailable
- [ ] T6: Optimal-split execution — call `POST /api/exec-algos/optimal-split` for orders above size threshold, split using `optimal_slice_sizes`
- [ ] T7: Optimal-split fallback — simple TWAP (equal slices) when API unavailable
- [ ] T8: Configuration — `[mentat.kelly]`, `[mentat.cvar]`, `[mentat.exec_algo]` sections in Crank config
- [ ] T9: Tests — unit tests for each integration point with mock API responses and fallback scenarios

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A (Crank-side wiring)
- [ ] export + ingestion validation: API response parsing validated
- [ ] parity test pass/fail: Unit tests for all integration points

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank] src/position_sizing.rs` | Kelly integration |
| `[crank] src/risk_management.rs` | CVaR gating |
| `[crank] src/order_execution.rs` | Optimal-split integration |
| `[crank] tests/test_quant_wiring.rs` | Unit tests |
