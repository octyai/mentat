# PRD — Promotion Poller Circuit Breaker & Exponential Backoff

**Doc ID:** M-PRD-076
**Priority:** P0
**Phase scope:** Phase 9 — Track A
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Harden the promotion poller's infinite loop in `inference.rs::spawn_promotion_poller()` by adding failure counting and exponential backoff. After 5 consecutive failures, back off up to 5 minutes; reset counter on any success.

---

## Context

Phase 8 added spawn_promotion_poller as an infinite loop polling `/api/models/{id}` every 5s to detect promotion events. If Mentat is temporarily unavailable or network is degraded, the poller hammers the API with requests, wasting bandwidth and CPU. No backoff mechanism exists. The poller needs circuit-breaker semantics: probe once, fail, then exponentially back off until the service recovers.

---

## Phase Scope

1. **Failure counter:** Track consecutive request failures in spawn_promotion_poller
2. **Exponential backoff:** On Nth consecutive failure (N >= 1), sleep for min(2^N, 5m) before retry
3. **Success reset:** On any success (200 OK response), reset counter to 0
4. **Network-aware:** Distinguish network errors from HTTP 4xx (client errors) — retry network, skip 4xx

---

## Non-goals

- No changes to promotion event logic or model hotswap
- No persistent backoff state across restarts
- No alerts or monitoring (covered by observability layer)

---

## Interfaces / Contracts

None. Internal poller enhancement.

---

## Acceptance Criteria

- Failure counter incremented on API failures (5xx, network timeout, etc.)
- After 5 consecutive failures, poller backs off: 2, 4, 8, 16, 32 seconds (capped at 5 minutes)
- Success (200 OK) resets counter immediately
- Backoff duration logged at debug level
- No API hammering during outages (verify via load test)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Exponential backoff cascades; service recovery delayed | Cap max backoff at 5m; reset counter on single success |
| Distinguish transient network errors from permanent failures | Retry on timeout/connection error; skip on 4xx (client error) |

---

## Cross-Repo Work Items

- `[repo: crank]` Backoff logic in spawn_promotion_poller
