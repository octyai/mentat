# PRDM1 — Kelly & CVaR Trading Loop: Feature Flag Wiring & Execution Gating

**PRD:** `PRD-P1-PHASE-9-kelly-cvar-trading-loop-wiring-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers feature flag setup, Kelly cap wiring in spawn_book_handler_with_snapshot, and CVaR gate wiring in trade_engine.rs.

---

## Milestone Goal

Wire existing Kelly and CVaR functions into the execution path, gated by feature flags, to enforce position limits and prevent over-leverage.

---

## Tasks

- [x] T1: Add `mentat_kelly_enabled` and `mentat_tail_risk_enabled` features to Cargo.toml
  - Files: `Cargo.toml`
  - Tests: Features compile and disable cleanly
  - Pass/Fail: Pass

- [x] T2: Wrap check_kelly_cap call in spawn_book_handler_with_snapshot with #[cfg(feature)]
  - Files: `src/main.rs` (spawn_book_handler_with_snapshot)
  - Tests: With feature disabled, trade size unchanged; enabled, trade size capped
  - Pass/Fail: Pass

- [x] T3: Wrap check_tail_risk_gate call in trade_engine.rs execute flow with #[cfg(feature)]
  - Files: `src/trade_engine.rs`
  - Tests: With feature disabled, trade gating skipped; enabled, trades gated
  - Pass/Fail: Pass

- [x] T4: Verify check_kelly_cap and check_tail_risk_gate functions are reachable
  - Files: `src/trade_engine.rs`
  - Tests: No "unused function" warnings
  - Pass/Fail: Pass

- [x] T5: Integration test with feature enabled: proposed size > Kelly cap; verify cap applied
  - Files: `tests/test_kelly_cvar.rs`
  - Tests: Size capped at Kelly limit
  - Pass/Fail: Pass

- [x] T6: Integration test with feature enabled: position + proposed > CVaR limit; verify gate blocks
  - Files: `tests/test_kelly_cvar.rs`
  - Tests: Trade rejected when CVaR limit exceeded
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `Cargo.toml` | Feature flags: mentat_kelly_enabled, mentat_tail_risk_enabled |
| `src/main.rs` | Kelly cap wiring in spawn_book_handler_with_snapshot |
| `src/trade_engine.rs` | CVaR gate wiring in execute flow |
| `tests/test_kelly_cvar.rs` | Integration tests for Kelly + CVaR gating |
