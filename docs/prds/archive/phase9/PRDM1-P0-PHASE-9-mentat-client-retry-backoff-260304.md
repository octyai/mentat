# PRDM1 — Mentat Client Retry: 3-Attempt Loop & Jittered Exponential Backoff

**PRD:** `PRD-P0-PHASE-9-mentat-client-retry-backoff-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers retry loop (max 3 attempts), exponential backoff with jitter, and retry-eligible error classification.

---

## Milestone Goal

Implement 3-attempt jittered exponential backoff in mentat_client::call() for transient failures (5xx/timeout), skipping retries on client errors (4xx).

---

## Tasks

- [x] T1: Wrap mentat_client::call() in for loop: max 3 attempts
  - Files: `src/mentat_client.rs`
  - Tests: Verify loop runs ≤3 times
  - Pass/Fail: Pass

- [x] T2: Classify errors as retry-eligible (5xx, timeout) vs skip (4xx)
  - Files: `src/mentat_client.rs`
  - Tests: 500 retries; 400 returns immediately
  - Pass/Fail: Pass

- [x] T3: Implement jittered_backoff(base_ms, attempt) helper
  - Files: `src/mentat_client.rs`
  - Tests: Backoff durations: ~100ms, ~200ms, ~400ms (±25% jitter)
  - Pass/Fail: Pass

- [x] T4: Sleep jittered_backoff between retries
  - Files: `src/mentat_client.rs`
  - Tests: Verify sleep durations in mock test
  - Pass/Fail: Pass

- [x] T5: Log retry attempt at info level; backoff duration at debug level
  - Files: `src/mentat_client.rs`
  - Tests: grep logs for "retrying attempt"
  - Pass/Fail: Pass

- [x] T6: Integration test: mock Mentat returns 500 twice, 200 on 3rd; verify success
  - Files: `tests/test_mentat_client.rs`
  - Tests: Assert 2 retries + 1 final success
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
| `src/mentat_client.rs` | Retry loop, jittered backoff, error classification |
| `tests/test_mentat_client.rs` | Integration test for retry behavior |
