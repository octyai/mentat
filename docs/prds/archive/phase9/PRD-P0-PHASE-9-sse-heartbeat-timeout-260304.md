# PRD — SSE Heartbeat Timeout & Auto-Reconnect

**Doc ID:** M-PRD-077
**Priority:** P0
**Phase scope:** Phase 9 — Track A
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Add heartbeat timeout to the SSE connection in `mentat_sse.rs`. Track the timestamp of the last received event; if no event (including heartbeat) arrives within 90 seconds, trigger a reconnect via closure of the current stream and restart of the connect loop.

---

## Context

Phase 8 added SSE subscription for live event streaming. The current implementation does not handle connection stalls: if the server stops sending (even heartbeats), the connection hangs indefinitely and Crank loses visibility into promotion events. A 90s heartbeat timeout is standard for SSE; exceeding it signals a stalled connection that should be re-established.

---

## Phase Scope

1. **Last-event timestamp:** Track `last_event_at: Instant` in SseConfig or connect_and_stream loop
2. **Timeout check:** Use tokio::select! with timeout branch: if no event for 90s, break from read loop
3. **Reconnect:** On timeout, close stream and restart connect_and_stream loop (existing retry logic applies)
4. **Heartbeat events:** Confirm Mentat emits heartbeats at <90s intervals (or SSE spec requires it)

---

## Non-goals

- No changes to event processing logic
- No custom heartbeat injection (rely on server)
- No timeout parameter exposure (hardcoded 90s for Phase 9)

---

## Interfaces / Contracts

None. Internal SSE protocol enhancement.

---

## Acceptance Criteria

- SseConfig stores last_event_at timestamp
- tokio::select! on stream read includes 90s timeout branch
- On timeout, stream closes and reconnect loop restarts
- Integration test simulates server silence for >90s; verifies reconnect within 100s
- All events continue flowing post-reconnect

---

## Risks

| Risk | Mitigation |
|------|------------|
| 90s timeout too short/long; false positives | Monitor in staging; adjust if needed |
| Reconnect loop thrashes if server is down | Backoff applied by promotion_poller circuit breaker; SSE retries independently |

---

## Cross-Repo Work Items

- `[repo: crank]` Heartbeat timeout in mentat_sse.rs::connect_and_stream
