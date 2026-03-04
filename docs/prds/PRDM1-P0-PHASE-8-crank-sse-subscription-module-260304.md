# PRDM1 — Crank SSE Subscription Module: Client, Parsing, Reconnection

**PRD:** `PRD-P0-PHASE-8-crank-sse-subscription-module-260304.md`
**Status:** Planned
**Last updated:** 2026-03-04

> PRDM1 covers the SSE client implementation in Crank's mentat_client.rs: connection, event parsing, reconnection with backoff, keepalive handling, and event dispatch.

---

## Milestone Goal

Implement `SseSubscriber` in Crank that connects to Mentat's SSE endpoint, parses events, handles reconnection with exponential backoff, and dispatches events to registered handlers.

---

## Tasks

- [ ] T1: `SseSubscriber` struct — connection to `GET /api/events/stream?types={filter}` with `Accept: text/event-stream`
- [ ] T2: SSE parser — parse `id:`, `event:`, `data:` fields, handle double-newline delimiters
- [ ] T3: Reconnection protocol — store last event ID, exponential backoff (1s → 60s max), reconnect with `?since_id={last_id}`, reset backoff on success
- [ ] T4: Keepalive handling — detect `:keepalive` comments, trigger reconnect if no keepalive within 90s
- [ ] T5: Event dispatch — route parsed events to registered handlers by event type
- [ ] T6: Error handling — log network/parse/handler errors without crashing subscriber thread
- [ ] T7: Configuration — `mentat_url`, `event_types`, `reconnect_base_ms`, `reconnect_max_ms`, `keepalive_timeout_ms`
- [ ] T8: Tests — unit tests for parser, reconnection logic, dispatch, keepalive timeout

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A (Crank-side client module)
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: Unit tests for SSE client

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank] src/mentat_client.rs` or `src/mentat_sse.rs` | SSE subscriber implementation |
| `[crank] tests/test_mentat_sse.rs` | Unit tests |
