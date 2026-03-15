# PRD — Message Bus Panic Elimination

**Doc ID:** M-PRD-098
**Priority:** P0
**Phase scope:** Phase 11 — Track A
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Replace 4 panic!() calls in message_bus.rs with Result::Err or logged fallback. All 4 panics are in test code (#[cfg(test)]); scope includes converting test panics to proper assertions and verifying production code remains panic-free.

---

## Context

Audit found 4 panic!() calls in message_bus.rs, all isolated to test code. However, Phase 11 enforces complete elimination of panic!() outside of acceptable init-phase abort patterns. Test code panics should be converted to assertions (assert!, panic!("test assertion") patterns) for clarity and consistency.

---

## Phase Scope

1. **Identify all panic!() calls:** Audit message_bus.rs test code for all panic!() invocations.
2. **Convert test panics:** Replace test panic!() with proper assert! or assert_eq! statements where applicable.
3. **Verify production code:** Confirm no panic!() calls exist outside #[cfg(test)] blocks.
4. **Document panic policy:** Record that message_bus.rs is panic-free in production.

---

## Non-goals

- No changes to message bus logic or protocol
- No performance optimization of message routing
- No new message bus features

---

## Interfaces / Contracts

None. Internal test code cleanup.

---

## Acceptance Criteria

- `grep -rn "panic!()" src/message_bus.rs` returns 0 matches outside #[cfg(test)] blocks
- All test code panic!() converted to assert!() or panic!("test: ...") with explicit test context
- Production code audit confirms zero panic!() calls in message_bus.rs
- CI test suite passes; no test regressions

---

## Risks

| Risk | Mitigation |
|------|------------|
| Converting panic!() to assert!() changes test behavior | Review each conversion carefully; ensure test still validates same conditions |
| Incomplete grep search misses panic!() calls | Run grep multiple times with different patterns (panic, panic!, unwrap) |

---

## Cross-Repo Work Items

- `[repo: crank]` Test code cleanup: message bus panic elimination
