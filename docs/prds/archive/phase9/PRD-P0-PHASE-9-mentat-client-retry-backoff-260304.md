# PRD — Mentat Client Retry & Jittered Exponential Backoff

**Doc ID:** M-PRD-078
**Priority:** P0
**Phase scope:** Phase 9 — Track A
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Implement 3-attempt jittered exponential backoff in `mentat_client.rs::call()`. Retry transient errors (5xx, network timeout) up to 3 times with exponential backoff (base 2, jitter ±25%). Skip retries for client errors (4xx), returning early with error.

---

## Context

Phase 8 introduced mentat_client as the primary API communication layer. Currently, individual API calls (kelly sizing, tail risk, optimal split) fail immediately on any error. Network flakes and transient Mentat outages cause hard failures. A standard 3-attempt exponential backoff with jitter reduces the thundering herd effect and allows transient failures to resolve naturally.

---

## Phase Scope

1. **Attempt loop:** Call API up to 3 times on retry-eligible errors
2. **Exponential backoff:** Sleep base_ms * 2^(attempt) with ±25% jitter before retry
3. **Retry eligibility:** Retry on 5xx, timeout, connection refused; skip on 4xx (client error, bad request)
4. **Jitter function:** `jittered_backoff(base_ms, attempt) -> Duration` helper
5. **Logging:** Info level on retries, debug on backoff duration

---

## Non-goals

- No circuit breaker (covered by promotion_poller in M-PRD-076)
- No request timeout override (use existing tokio defaults)
- No fallback to cached responses

---

## Interfaces / Contracts

None. Internal retry logic in mentat_client.

---

## Acceptance Criteria

- mentat_client::call() retries up to 3 times on 5xx/timeout
- Exponential backoff: 1st retry ~100ms ±jitter, 2nd ~200ms ±jitter, 3rd ~400ms ±jitter
- 4xx errors return immediately without retry
- Jitter calculated as `Duration::from_millis((rng.next_u32() % (base_ms / 4)) as u64 - base_ms / 8)`
- Integration test verifies retry on simulated 500 error

---

## Risks

| Risk | Mitigation |
|------|------------|
| Max delay (400ms + jitter) accumulates; user impact | 3 attempts + backoff = ~700ms worst case, acceptable for non-critical calls |
| Retry storms on permanent 5xx errors | Each retry is spaced out; combined with poller backoff, acceptable |

---

## Cross-Repo Work Items

- `[repo: crank]` Retry logic in mentat_client.rs::call()
