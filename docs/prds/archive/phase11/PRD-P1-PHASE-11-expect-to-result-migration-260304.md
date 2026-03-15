# PRD — Expect-to-Result Migration

**Doc ID:** M-PRD-102
**Priority:** P1
**Phase scope:** Phase 11 — Track C
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Audit .expect() calls outside copytrade module (M-PRD-097). Convert hot-path expects to Result in execution, order management, and strategy evaluation paths. Leave .expect() in startup/init code where panic is acceptable and documented.

---

## Context

Phase 10 and 11 track A address critical panic sites (.expect in SSE, locks in copytrade, panic!() calls). This PRD handles remaining .expect() calls in secondary paths. Hot paths (order execution, strategy eval, risk management) must not panic; init-phase code may use .expect() if documented.

---

## Phase Scope

1. **Audit all .expect() calls:** Grep for .expect() outside Phase 10/11-A scope (copytrade, sse, exec_algos).
2. **Categorize by path:** Identify hot-path expects vs. init-phase expects.
3. **Convert hot-path expects:** Replace with ? or explicit error handling in execution/strategy paths.
4. **Document init expects:** Add // SAFETY: init-phase panic acceptable comments for startup code.
5. **Test error recovery:** Add integration test confirming trading continues on .expect() error in hot path.

---

## Non-goals

- No changes to execution strategy or algorithm dispatch
- No performance optimization beyond panic avoidance
- No new trading features

---

## Interfaces / Contracts

None. Internal error handling hardening.

---

## Acceptance Criteria

- Audit identifies all .expect() calls outside M-PRD-097/098/099 scope
- Hot-path .expect() converted to ? or explicit error handling
- Remaining .expect() in init code documented with // SAFETY comments
- Zero .expect() in execution, order management, strategy evaluation paths
- Integration test confirms trading resilience on error

---

## Risks

| Risk | Mitigation |
|------|------------|
| Incorrectly categorizing init-phase code as hot path | Review init code carefully; ensure no trading decisions in startup |
| Error propagation changes caller behavior | Trace error flow through trading loop; verify all handlers exist |

---

## Cross-Repo Work Items

- `[repo: crank]` Error handling: expect-to-result migration in hot paths
