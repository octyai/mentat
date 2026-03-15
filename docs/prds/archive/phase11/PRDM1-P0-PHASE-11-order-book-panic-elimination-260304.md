# PRDM1 — Order Book & Remaining Panic Elimination: Codebase Audit

**PRD:** `PRD-P0-PHASE-11-order-book-panic-elimination-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers conversion of 2 panic!() calls in order_book.rs test code and comprehensive codebase audit to identify all remaining panic!() calls for elimination.

---

## Milestone Goal

Eliminate test-code panics in order_book.rs and conduct systematic codebase audit to identify and document all production panic!() calls for Phase 11 elimination.

---

## Tasks

- [ ] T1: Identify all panic!() calls in order_book.rs
  - Files: `src/order_book.rs`
  - Tests: Manual audit; grep -rn "panic!()" src/order_book.rs
  - Pass/Fail: 2 panic!() calls located and documented

- [ ] T2: Convert order_book.rs test panics to assertions
  - Files: `src/order_book.rs`
  - Tests: Compile check; tests pass with new assertions
  - Pass/Fail: All test panics converted; zero panic!() in production code

- [ ] T3: Comprehensive codebase panic audit
  - Files: `src/**/*.rs`
  - Tests: grep -rn "panic!()" src/ --include="*.rs" | review
  - Pass/Fail: All panic!() calls identified; spreadsheet created with location, context, classification

- [ ] T4: Audit main.rs for panic calls
  - Files: `src/main.rs`
  - Tests: grep for panic!(); classify as init-phase or hot-path
  - Pass/Fail: All main.rs panics documented; init-phase panics marked acceptable

- [ ] T5: Verify strategies/ modules panic-free
  - Files: `src/strategies/**/*.rs`
  - Tests: grep for panic!(); confirm all results are false positives or test code
  - Pass/Fail: Zero panic!() in production strategy code

- [ ] T6: Document panic policy and remaining work
  - Files: `docs/safety.md`, `ROADMAP.md`
  - Tests: Code review; ensure audit results documented
  - Pass/Fail: Panic audit published; remaining work itemized for Phase 12

- [ ] T7: Create panic elimination PRDs for Phase 12 (if needed)
  - Files: `docs/prds/`
  - Tests: Any high-risk panics identified → create Phase 12 PRD
  - Pass/Fail: Phase 12 panic PRDs created for remaining high-risk sites

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All panic conversions verified

---

## Artifacts

| File | Description |
|------|-------------|
| `src/order_book.rs` | Test panic!() converted to assert!() |
| `docs/safety.md` | Panic audit results and policy |
| `docs/panic-audit-phase11.csv` | Comprehensive panic call inventory |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
