# PRDM1 — Message Bus Panic Elimination: Test Code Cleanup

**PRD:** `PRD-P0-PHASE-11-message-bus-panic-elimination-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers conversion of 4 panic!() calls in message_bus.rs test code to proper assertions and verification that production code remains panic-free.

---

## Milestone Goal

Convert all test-code panic!() calls to proper test assertions (assert!, panic!("test: ...")) and verify production code has zero panic!() calls outside acceptable patterns.

---

## Tasks

- [ ] T1: Identify all panic!() calls in message_bus.rs
  - Files: `src/message_bus.rs`
  - Tests: Manual audit; grep -rn "panic!()" src/message_bus.rs
  - Pass/Fail: 4 panic!() calls located and documented

- [ ] T2: Categorize panic calls (test vs. production)
  - Files: `src/message_bus.rs`
  - Tests: Review each panic for context; categorize by #[cfg(test)]
  - Pass/Fail: All 4 panics confirmed as test-only

- [ ] T3: Convert test panic!() to assert!() or panic!("test: ...")
  - Files: `src/message_bus.rs`
  - Tests: Compile check; verify tests still pass
  - Pass/Fail: All test panics converted; tests pass with new assertions

- [ ] T4: Verify production code remains panic-free
  - Files: `src/message_bus.rs`
  - Tests: grep for panic!() outside #[cfg(test)]
  - Pass/Fail: Zero panic!() matches in production code

- [ ] T5: Document panic policy for message_bus.rs
  - Files: `src/message_bus.rs`, `docs/safety.md`
  - Tests: Code review; ensure safety policy documented
  - Pass/Fail: Message bus panic policy documented; referenced in safety guide

- [ ] T6: CI check for message_bus panic regressions
  - Files: `.github/workflows/ci.yml` (or similar)
  - Tests: Add grep step to prevent panic!() reintroduction
  - Pass/Fail: CI pipeline includes panic check; passes on main

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All test assertions pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/message_bus.rs` | Test panic!() converted to assert!(); production panic-free |
| `docs/safety.md` | Panic policy documented |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
