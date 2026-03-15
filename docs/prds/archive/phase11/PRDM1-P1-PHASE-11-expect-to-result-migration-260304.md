# PRDM1 — Expect-to-Result Migration: Hot Path Hardening

**PRD:** `PRD-P1-PHASE-11-expect-to-result-migration-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers audit of .expect() calls outside Phase 10/11-A scope and systematic conversion of hot-path .expect() to Result-based error handling.

---

## Milestone Goal

Eliminate .expect() from order execution, strategy evaluation, and risk management paths. Hot-path .expect() converted to ? or explicit error handling; init-phase .expect() documented as acceptable.

---

## Tasks

- [ ] T1: Comprehensive audit of all .expect() calls
  - Files: `src/**/*.rs` (exclude copytrade, sse, exec_algos from Phase 10/11-A)
  - Tests: grep -rn "\.expect()" src/ | review and categorize
  - Pass/Fail: All .expect() calls documented; categorized as hot-path or init-phase

- [ ] T2: Identify hot-path .expect() calls
  - Files: `src/execution.rs`, `src/strategy_eval.rs`, `src/risk_check.rs`, etc.
  - Tests: Trace .expect() to trading loop; identify hot vs. init paths
  - Pass/Fail: All hot-path .expect() flagged for conversion

- [ ] T3: Convert hot-path .expect() to Result
  - Files: `src/execution.rs`, `src/strategy_eval.rs`, `src/risk_check.rs`
  - Tests: Compile check; verify error propagation through trading loop
  - Pass/Fail: All hot-path .expect() converted to ? or explicit error handling

- [ ] T4: Document init-phase .expect() calls
  - Files: `src/main.rs`, `src/init.rs`, etc.
  - Tests: Code review; add // SAFETY: init-phase panic acceptable comments
  - Pass/Fail: All remaining .expect() in init code documented

- [ ] T5: Test trading loop error resilience
  - Files: `tests/test_trading_error_handling.rs`
  - Tests: Trigger errors in each converted .expect() site; verify trading continues
  - Pass/Fail: Trading loop handles all error cases gracefully

- [ ] T6: Integration test: end-to-end error recovery
  - Files: `tests/test_end_to_end_resilience.rs`
  - Tests: Simulate error in strategy eval, risk check, execution; verify recovery
  - Pass/Fail: End-to-end trading continues on error

- [ ] T7: Documentation and code review
  - Files: `src/execution.rs`, `src/strategy_eval.rs`, `src/risk_check.rs`, etc.
  - Tests: Peer review; ensure error handling policy clear
  - Pass/Fail: All conversions reviewed; error handling patterns documented

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All hot-path .expect() conversions tested; init-phase .expect() documented

---

## Artifacts

| File | Description |
|------|-------------|
| `src/execution.rs` | Hot-path .expect() converted to Result |
| `src/strategy_eval.rs` | Hot-path .expect() converted to Result |
| `src/risk_check.rs` | Hot-path .expect() converted to Result |
| `src/main.rs` | Init-phase .expect() documented |
| `tests/test_trading_error_handling.rs` | Hot-path error resilience test |
| `tests/test_end_to_end_resilience.rs` | End-to-end error recovery test |
| `docs/error-handling-policy.md` | Hot path vs. init phase policy |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
