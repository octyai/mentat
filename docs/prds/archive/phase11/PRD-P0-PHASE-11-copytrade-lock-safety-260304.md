# PRD — Copytrade Lock Safety

**Doc ID:** M-PRD-097
**Priority:** P0
**Phase scope:** Phase 11 — Track A
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Eliminate 6 `.expect("lock...")` calls in polymarket_copytrade.rs by replacing with match lock() + graceful error propagation via anyhow::Result. Introduce acquire() helper macro/function for consistent lock acquisition patterns.

---

## Context

Lock acquisition in polymarket_copytrade.rs currently uses `.expect("lock...")` to handle potential poisoning errors, which can cause process panic if a lock holder panics before releasing. This violates Phase 11's safety hardening goals.

Audit found 6 unsafe lock expect calls in both test and production code paths. Phase 10 addressed critical panic sites (SSE, exec_algos), but lock safety remains an edge case that requires systematic elimination.

---

## Phase Scope

1. **Audit all lock() calls:** Identify all `.expect("lock...")` patterns in polymarket_copytrade.rs and related modules.
2. **Create acquire() helper:** Define a macro or function that wraps lock acquisition with Result-based error handling.
3. **Replace all lock expects:** Convert all 6 `.expect("lock...")` to match lock() + error propagation.
4. **Test lock poisoning:** Add test case that simulates lock poisoning; verify graceful error handling.

---

## Non-goals

- No changes to synchronization strategy (Mutex remains as-is)
- No performance optimization of lock contention
- No new copytrade features or capabilities

---

## Interfaces / Contracts

None. Internal lock safety hardening.

---

## Acceptance Criteria

- `grep -rn "\.expect(\"lock" src/polymarket_copytrade.rs` returns 0 matches
- All lock acquisitions return anyhow::Result with descriptive error context
- acquire() helper macro/function defined and used consistently
- Unit test confirms lock poisoning error is handled without panic
- Integration test confirms copytrade continues operating when lock is temporarily unavailable

---

## Risks

| Risk | Mitigation |
|------|------------|
| Lock error handling silently suppresses real issues | Log all lock errors; add telemetry for lock poisoning frequency |
| Changing lock pattern introduces new race conditions | Review all callers of acquire() macro; ensure error handling path is safe |
| acquire() macro complexity makes code harder to understand | Document macro with examples; use in PR review |

---

## Cross-Repo Work Items

- `[repo: crank]` Lock safety: copytrade lock error handling
