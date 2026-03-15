# PRDM1 — SSE Heartbeat Timeout: Last-Event Tracking & Auto-Reconnect

**PRD:** `PRD-P0-PHASE-9-sse-heartbeat-timeout-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers last_event_at timestamp tracking, tokio::select! timeout branch, and reconnect trigger logic.

---

## Milestone Goal

Detect stalled SSE connections via 90s heartbeat timeout; trigger reconnect if no event (including heartbeat) arrives within 90 seconds.

---

## Tasks

- [x] T1: Add last_event_at: Instant to SseConfig or local connect_and_stream state
  - Files: `src/mentat_sse.rs`
  - Tests: Timestamp updated on event recv
  - Pass/Fail: Pass

- [x] T2: Update last_event_at on every event arrival (including heartbeat)
  - Files: `src/mentat_sse.rs`
  - Tests: Timestamp advances for each event
  - Pass/Fail: Pass

- [x] T3: Implement tokio::select! timeout branch: if elapsed > 90s since last_event_at, break
  - Files: `src/mentat_sse.rs` (connect_and_stream)
  - Tests: Timeout triggers after 90s silence
  - Pass/Fail: Pass

- [x] T4: On timeout, close stream; reconnect_loop will restart connection
  - Files: `src/mentat_sse.rs`
  - Tests: Stream closed; reconnect initiated
  - Pass/Fail: Pass

- [x] T5: Log timeout event at info level
  - Files: `src/mentat_sse.rs`
  - Tests: Grep logs for "SSE heartbeat timeout"
  - Pass/Fail: Pass

- [x] T6: Integration test: simulate server silence >90s; verify reconnect within 100s
  - Files: `tests/test_sse_heartbeat.rs`
  - Tests: Assert reconnect timestamp after silence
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
| `src/mentat_sse.rs` | Last-event tracking + timeout branch in connect_and_stream |
| `tests/test_sse_heartbeat.rs` | Integration test for heartbeat timeout |
