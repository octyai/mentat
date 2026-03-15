# PRD — Graceful Shutdown Coordination

**Doc ID:** M-PRD-075
**Priority:** P0
**Phase scope:** Phase 9 — Track A
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Replace `mem::forget(shutdown_tx)` in Crank's `main.rs` with proper signal handler wiring. Implement ctrl-c capture that gracefully terminates spawned background tasks (SSE, promotion poller, book handler) via JoinHandle await with 5-second timeout per task.

---

## Context

Phase 8 introduced spawn_sse_loop, spawn_promotion_poller, and spawn_book_handler as long-lived background tasks. Currently, these run until process termination; there is no graceful shutdown path. The `mem::forget(shutdown_tx)` pattern in main.rs discards the shutdown signal channel, preventing coordinated task termination. On SIGINT (ctrl-c), tasks are abruptly killed, risking incomplete state writes or hung connections.

---

## Phase Scope

1. **Signal handler:** Capture SIGINT via `tokio::signal::ctrl_c()` in a select! block
2. **Task coordination:** Wire shutdown_tx into each spawned task; recv() signals termination
3. **JoinHandle await:** Replace mem::forget with Task.await, timeout at 5s per task
4. **Startup sequence:** Ensure all tasks are spawned before entering shutdown wait loop

---

## Non-goals

- No changes to task logic (SSE, poller, book handler remain as-is)
- No persistent shutdown state storage
- No graceful degradation of orders mid-flight (out of scope for Phase 9)

---

## Interfaces / Contracts

None. Internal shutdown protocol only.

---

## Acceptance Criteria

- `grep -rn "mem::forget" src/` returns 0 matches
- Ctrl-c triggers shutdown_tx broadcast
- Each spawned JoinHandle awaits with 5s timeout
- All background tasks terminate within 5s per task
- Integration test confirms shutdown completes within 15s total (3 tasks × 5s timeout)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Timeout too short, truncating graceful cleanup | Start with 5s; telemetry will surface if exceeded |
| Deadlock in shutdown sequence | Use broadcast channel (1→N) to avoid waiting on individual recv |
| Tasks ignore shutdown signal | Audit each task's main loop to confirm graceful exit on signal |

---

## Cross-Repo Work Items

- `[repo: crank]` Shutdown handler in main.rs, task coordination via broadcast channel
