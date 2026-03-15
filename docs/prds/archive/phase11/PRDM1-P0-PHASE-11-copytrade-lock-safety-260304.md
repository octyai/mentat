# PRDM1 — Copytrade Lock Safety: Panic-Free Lock Acquisition

**PRD:** `PRD-P0-PHASE-11-copytrade-lock-safety-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers systematic elimination of 6 `.expect("lock...")` calls in polymarket_copytrade.rs by introducing acquire() helper macro and Result-based error propagation.

---

## Milestone Goal

Eliminate all unsafe lock acquisition patterns in copytrade module. Replace `.expect("lock...")` with acquire() macro that returns anyhow::Result, enabling graceful error recovery if lock is poisoned or unavailable.

---

## Tasks

- [ ] T1: Audit polymarket_copytrade.rs for all lock() calls
  - Files: `src/polymarket_copytrade.rs`
  - Tests: Manual audit; count all `.expect("lock")` occurrences
  - Pass/Fail: 6 unsafe lock patterns identified and documented

- [ ] T2: Design and implement acquire() helper macro
  - Files: `src/lib.rs` or `src/sync_utils.rs`
  - Tests: Unit test macro with successful lock, failed lock (simulated poisoning)
  - Pass/Fail: Macro compiles; both success and error paths tested

- [ ] T3: Replace all 6 `.expect("lock...")` with acquire() macro
  - Files: `src/polymarket_copytrade.rs`
  - Tests: Compile check; grep returns 0 matches for `.expect("lock`
  - Pass/Fail: All 6 calls converted; code compiles without warnings

- [ ] T4: Add error handling for lock acquisition failures
  - Files: `src/polymarket_copytrade.rs`
  - Tests: Unit test each call site; verify error is logged and handled gracefully
  - Pass/Fail: All lock errors return anyhow::Result; no panics on error

- [ ] T5: Test lock poisoning scenario
  - Files: `tests/test_copytrade_lock_safety.rs`
  - Tests: Spawn thread holding lock, panic inside; verify main thread detects poisoning and handles error
  - Pass/Fail: Lock poisoning error caught and handled without crash; operation continues

- [ ] T6: Integration test copytrade resilience
  - Files: `tests/test_copytrade_integration.rs`
  - Tests: Simulate lock unavailability (using mock); verify copytrade handles gracefully and resumes
  - Pass/Fail: Copytrade continues operating when lock temporarily unavailable; trades execute correctly

- [ ] T7: Documentation and safety comments
  - Files: `src/polymarket_copytrade.rs`
  - Tests: Code review; ensure all acquire() calls documented with intent
  - Pass/Fail: All acquire() calls have // SAFETY or // ERROR HANDLING comments

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All lock safety tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/polymarket_copytrade.rs` | Lock acquisition using acquire() macro; zero .expect("lock") |
| `src/sync_utils.rs` | acquire() macro implementation |
| `tests/test_copytrade_lock_safety.rs` | Lock poisoning test |
| `tests/test_copytrade_integration.rs` | Copytrade resilience test |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
