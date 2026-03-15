# PRD — Order Book & Remaining Panic Elimination

**Doc ID:** M-PRD-099
**Priority:** P0
**Phase scope:** Phase 11 — Track A
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Replace 2 panic!() calls in order_book.rs with proper error handling. Comprehensive audit of all remaining .rs files for production panic!() calls to eliminate any additional panic sites across main.rs and strategies modules.

---

## Context

Audit found 2 panic!() calls in order_book.rs (both test-only) and confirmed no ws_router.rs exists and strategies modules are panic-free. Phase 11 requires systematic panic elimination across the entire codebase. This PRD completes the panic-free transition for trading-critical modules.

---

## Phase Scope

1. **Order book panic elimination:** Replace 2 test panic!() calls in order_book.rs with assertions.
2. **Comprehensive panic audit:** Search entire codebase for panic!() outside acceptable init patterns.
3. **Main.rs audit:** Check main.rs for panic!() calls; eliminate or document as init-phase abort.
4. **Strategies audit:** Verify strategies/ modules are panic-free; document findings.

---

## Non-goals

- No changes to order book data structure or matching logic
- No performance optimization of order matching
- No new order book features

---

## Interfaces / Contracts

None. Internal panic elimination.

---

## Acceptance Criteria

- `grep -rn "panic!()" src/order_book.rs` returns 0 matches outside #[cfg(test)] assertions
- Comprehensive codebase grep for panic!() identifies all remaining calls
- All production panic!() calls documented as init-phase abort or converted to Err handling
- Zero panic!() in trading-path code (execution, order management, strategy evaluation)
- CI test suite passes; all tests validate expected conditions without panic

---

## Risks

| Risk | Mitigation |
|------|------------|
| Missing panic!() calls in complex macros or auto-generated code | Use multiple grep patterns; manual review of high-risk files |
| Legitimate init-phase abort panics incorrectly flagged | Document allowed panic patterns in code comments |

---

## Cross-Repo Work Items

- `[repo: crank]` Safety: order book and codebase-wide panic elimination
