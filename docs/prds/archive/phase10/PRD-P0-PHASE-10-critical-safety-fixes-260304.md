# PRD — Critical Safety Fixes

**Doc ID:** M-PRD-087
**Priority:** P0
**Phase scope:** Phase 10 — Track A
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Address three critical safety vulnerabilities in Crank: (1) SSE `.expect()` calls that can panic on network errors → Result-based error handling; (2) unsafe static counter in promotion poller → AtomicU32 with proper synchronization; (3) unreachable!() in exec_algo logic → Err return for unrecognized algorithm variants.

---

## Context

Phase 9 introduced robust resilience patterns (graceful shutdown, circuit breakers, retries). However, three latent safety risks remain:

1. **SSE panic risk:** `mentat_sse.rs` uses `.expect()` on Result types from network I/O, causing process panic on transient SSE errors. Phase 9's heartbeat timeout prevents detection if .expect() fails before timeout.

2. **Race condition in promotion poller:** `inference.rs` maintains a static counter (`PROMOTION_COUNTER`) without atomic operations or locks, creating undefined behavior under concurrent reads/writes from the poller task.

3. **Exec algo crash:** `exec_algos.rs` uses `unreachable!()` for unrecognized algorithm IDs. In production, a malformed config or new algorithm add without full deployment rollout triggers process panic.

These three fixes close critical production gaps.

---

## Phase Scope

1. **SSE .expect() → Result:** Audit all `.expect()` calls in `mentat_sse.rs`. Replace with `?` or explicit error logging + recovery.
2. **Static counter → AtomicU32:** Replace `static mut PROMOTION_COUNTER` with `static PROMOTION_COUNTER: AtomicU32`. Update all increments/reads to use atomic ops.
3. **unreachable!() → Err:** Change `unreachable!()` in `exec_algos.rs` algorithm dispatch to return Err with descriptive error message. Caller logs error and falls back to safe default.

---

## Non-goals

- No changes to SSE protocol or heartbeat logic (Phase 9 remains as-is)
- No new features or algorithm support
- No performance tuning beyond atomics best practices

---

## Interfaces / Contracts

None. Internal safety hardening.

---

## Acceptance Criteria

- `grep -rn "\.expect()" src/mentat_sse.rs` returns 0 matches (or only safe cases documented)
- `grep -rn "static mut" src/` returns 0 matches for promotion counter
- `grep -rn "unreachable!()" src/exec_algos.rs` returns 0 matches
- PROMOTION_COUNTER all reads/writes use `.load(Ordering::SeqCst)` and `.store(Ordering::SeqCst)`
- Exec algo dispatch returns Result<_, ExecAlgoError> with full error context
- Integration test confirms SSE graceful error recovery on network failure
- Integration test confirms exec algo dispatch handles unknown algorithm without panic

---

## Risks

| Risk | Mitigation |
|------|------------|
| Atomics ordering incorrect, still allows races | Use SeqCst for simplicity; audit with miri or ThreadSanitizer |
| SSE error handling suppresses real errors | Log all errors; ensure telemetry captures recovery path frequency |
| Exec algo error propagation breaks caller | Caller test ensures Err result is handled without panic |

---

## Cross-Repo Work Items

- `[repo: crank]` Safety fixes: SSE error handling, atomic counter, exec algo error dispatch
