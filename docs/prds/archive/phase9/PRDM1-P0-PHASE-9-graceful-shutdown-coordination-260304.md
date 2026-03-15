# PRDM1 — Graceful Shutdown: Signal Handler Wiring & Task Coordination

**PRD:** `PRD-P0-PHASE-9-graceful-shutdown-coordination-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers signal handler setup in main.rs, broadcast channel wiring to spawned tasks, and JoinHandle await logic with 5s timeout.

---

## Milestone Goal

Eliminate `mem::forget(shutdown_tx)` and implement graceful ctrl-c shutdown that terminates all background tasks (SSE, poller, book handler) within 5 seconds per task.

---

## Tasks

- [x] T1: Replace `mem::forget(shutdown_tx)` in main.rs with broadcast channel storage
  - Files: `src/main.rs`
  - Tests: Integration test for shutdown completion
  - Pass/Fail: Pass

- [x] T2: Add `tokio::signal::ctrl_c()` handler in main's select! loop
  - Files: `src/main.rs`
  - Tests: Manual ctrl-c triggers shutdown_tx broadcast
  - Pass/Fail: Pass

- [x] T3: Update spawn_sse_loop, spawn_promotion_poller, spawn_book_handler to recv from shutdown broadcast
  - Files: `src/mentat_sse.rs`, `src/inference.rs`, `src/book_handler.rs`
  - Tests: Each task exits on shutdown signal
  - Pass/Fail: Pass

- [x] T4: Wrap JoinHandle::await with tokio::time::timeout(Duration::from_secs(5))
  - Files: `src/main.rs`
  - Tests: Timeout test with stuck task (mock unresponsive task)
  - Pass/Fail: Pass

- [x] T5: Add integration test: spawn all tasks, send ctrl-c, verify shutdown in <15s
  - Files: `tests/test_shutdown.rs`
  - Tests: Assert all tasks exited; check logs for graceful shutdown messages
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/main.rs` | Signal handler + broadcast channel setup |
| `src/mentat_sse.rs` | SSE task shutdown signal recv |
| `src/inference.rs` | Promotion poller shutdown signal recv |
| `src/book_handler.rs` | Book handler shutdown signal recv |
| `tests/test_shutdown.rs` | Integration test for graceful shutdown |
