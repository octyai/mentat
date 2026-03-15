# PRDM1 — Top-20 Unwrap Hotspots: Trading-Path Hardening

**PRD:** `PRD-P0-PHASE-11-top-20-unwrap-hotspots-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers systematic elimination of top 20 highest-risk .unwrap() calls in trading-path files: inference.rs, trade_engine.rs, exchange_executor.rs, risk_manager.rs, position_manager.rs.

---

## Milestone Goal

Convert 20 highest-risk unwrap sites in trading-path files to Result-based error handling. Each converted site has unit test for error case; trading engine remains resilient on error.

---

## Tasks

- [ ] T1: Identify top 20 unwrap hotspots
  - Files: `src/inference.rs`, `src/trade_engine.rs`, `src/exchange_executor.rs`, `src/risk_manager.rs`, `src/position_manager.rs`
  - Tests: grep -rn "\.unwrap()" in each file; rank by criticality (trading path proximity)
  - Pass/Fail: Top 20 identified and ranked; audit spreadsheet created

- [ ] T2: Replace 5 high-risk unwraps in inference.rs
  - Files: `src/inference.rs`
  - Tests: Unit test each conversion; error case verified
  - Pass/Fail: All 5 converted; tests pass; no trading decision affected by error

- [ ] T3: Replace 5 high-risk unwraps in trade_engine.rs
  - Files: `src/trade_engine.rs`
  - Tests: Unit test each conversion; order execution path tested
  - Pass/Fail: All 5 converted; order execution continues on error

- [ ] T4: Replace 3 high-risk unwraps in exchange_executor.rs
  - Files: `src/exchange_executor.rs`
  - Tests: Unit test each conversion; API call path tested
  - Pass/Fail: All 3 converted; API failures handled gracefully

- [ ] T5: Replace 4 high-risk unwraps in risk_manager.rs
  - Files: `src/risk_manager.rs`
  - Tests: Unit test each conversion; risk check path tested
  - Pass/Fail: All 4 converted; risk checks remain accurate on error

- [ ] T6: Replace 3 high-risk unwraps in position_manager.rs
  - Files: `src/position_manager.rs`
  - Tests: Unit test each conversion; position tracking path tested
  - Pass/Fail: All 3 converted; position state consistency maintained

- [ ] T7: Integration test: trading continues on unwrap errors
  - Files: `tests/test_trading_resilience.rs`
  - Tests: Spawn trading engine; trigger errors in each converted site; verify trading continues
  - Pass/Fail: Trading resilience verified; all 20 error paths tested

- [ ] T8: Documentation and code review
  - Files: `src/inference.rs`, `src/trade_engine.rs`, `src/exchange_executor.rs`, `src/risk_manager.rs`, `src/position_manager.rs`
  - Tests: Peer review; ensure error handling intent documented
  - Pass/Fail: All 20 conversions reviewed and approved

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All 20 unwrap conversions tested; trading resilience verified

---

## Artifacts

| File | Description |
|------|-------------|
| `src/inference.rs` | 5 unwraps converted to ? / .unwrap_or_default() / .ok_or() |
| `src/trade_engine.rs` | 5 unwraps converted to Result |
| `src/exchange_executor.rs` | 3 unwraps converted to Result |
| `src/risk_manager.rs` | 4 unwraps converted to Result |
| `src/position_manager.rs` | 3 unwraps converted to Result |
| `tests/test_trading_resilience.rs` | Integration test for all 20 error paths |
| `docs/unwrap-hotspots-phase11.csv` | Audit of 20 sites and replacements |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
