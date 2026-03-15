# PRDM1 — Promotion Poller Circuit Breaker: Failure Counting & Exponential Backoff

**PRD:** `PRD-P0-PHASE-9-promotion-poller-circuit-breaker-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers failure counter, exponential backoff (2^N up to 5m), success reset, and network error detection.

---

## Milestone Goal

Add circuit breaker semantics to the promotion poller: fail fast on first attempt, then exponentially back off after 5 consecutive failures, resetting on success.

---

## Tasks

- [x] T1: Add failure_count: u32 to spawn_promotion_poller loop state
  - Files: `src/inference.rs`
  - Tests: failure_count incremented on API error
  - Pass/Fail: Pass

- [x] T2: Implement exponential backoff: sleep base_ms * 2^failure_count (capped 5m)
  - Files: `src/inference.rs` (backoff_duration helper)
  - Tests: Verify backoff durations: 1s, 2s, 4s, 8s, 16s, 32s, 64s, 128s, 256s, 300s
  - Pass/Fail: Pass

- [x] T3: Reset failure_count on 200 OK response
  - Files: `src/inference.rs`
  - Tests: failure_count reset to 0 after success
  - Pass/Fail: Pass

- [x] T4: Distinguish network errors (retry) from 4xx (skip)
  - Files: `src/inference.rs`
  - Tests: 404 does not increment counter; timeout does
  - Pass/Fail: Pass

- [x] T5: Log backoff duration at debug level
  - Files: `src/inference.rs`
  - Tests: grep logs for "backoff: Xms"
  - Pass/Fail: Pass

- [x] T6: Integration test: simulate API 500 for 5 requests, verify backoff
  - Files: `tests/test_promotion_poller.rs`
  - Tests: Assert delays between retries match exponential backoff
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
| `src/inference.rs` | Failure counter + exponential backoff in spawn_promotion_poller |
| `tests/test_promotion_poller.rs` | Integration test for circuit breaker |
