# PRDM1 — Critical Safety Fixes: Panic Elimination & Atomics

**PRD:** `PRD-P0-PHASE-10-critical-safety-fixes-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers elimination of .expect() panics in SSE, replacement of unsafe static mut with AtomicU32, and conversion of unreachable!() to Err in exec algo dispatch.

---

## Milestone Goal

Eliminate three critical safety vulnerabilities: SSE panic on network error, race condition in promotion counter, and exec algo crash on unknown algorithm. All three must be completed to close safety gap.

---

## Tasks

- [ ] T1: Audit mentat_sse.rs for all .expect() calls
  - Files: `src/mentat_sse.rs`
  - Tests: Unit test for each .expect() replacement, confirming error is handled without panic
  - Pass/Fail: All .expect() replaced; grep returns 0 matches (or only documented safe cases)

- [ ] T2: Replace .expect() with Result error handling in SSE
  - Files: `src/mentat_sse.rs`
  - Tests: Integration test simulates network failure; SSE recovers gracefully without panic
  - Pass/Fail: SSE error recovery verified; telemetry logs error event

- [ ] T3: Replace static mut PROMOTION_COUNTER with AtomicU32
  - Files: `src/inference.rs`
  - Tests: Unit test atomic operations; concurrent load/store operations
  - Pass/Fail: All counter operations use atomic methods; grep returns 0 matches for static mut

- [ ] T4: Update all promotion counter reads/writes to use AtomicU32 methods
  - Files: `src/inference.rs`
  - Tests: Integration test spawns 10 threads, increment counter 1000x each; verify final count == 10000
  - Pass/Fail: Counter reads/writes correct; no race conditions detected by ThreadSanitizer

- [ ] T5: Replace unreachable!() with Err in exec_algos.rs
  - Files: `src/exec_algos.rs`
  - Tests: Unit test passes unknown algorithm ID; verifies Err returned (not panic)
  - Pass/Fail: Exec algo dispatch returns Result; no unreachable!() calls remain

- [ ] T6: Add error fallback logic for unrecognized algorithms
  - Files: `src/exec_algos.rs`, `src/trading_loop.rs`
  - Tests: Integration test calls exec algo with unknown ID; trading loop logs error and falls back to safe default
  - Pass/Fail: Error logged and handled; no trading decision made with unrecognized algorithm

- [ ] T7: Add integration test: SSE error recovery + AtomicU32 concurrency + exec algo error handling
  - Files: `tests/test_critical_safety.rs`
  - Tests: Spawn SSE, concurrently read promotion counter, call exec algo with bad ID; all handled gracefully
  - Pass/Fail: All three paths verified in single integration test; no panics

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All safety tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat_sse.rs` | SSE error handling; replaced .expect() |
| `src/inference.rs` | Promotion counter as AtomicU32 |
| `src/exec_algos.rs` | Exec algo dispatch returns Result<_, ExecAlgoError> |
| `src/trading_loop.rs` | Error fallback logic for unrecognized algo |
| `tests/test_critical_safety.rs` | Integration test for all three safety fixes |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
