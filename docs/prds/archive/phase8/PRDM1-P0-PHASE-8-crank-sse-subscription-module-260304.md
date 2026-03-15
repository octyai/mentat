# PRDM1 — Crank SSE Subscription Module: Client, Parsing, Reconnection

**PRD:** `PRD-P0-PHASE-8-crank-sse-subscription-module-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers the SSE client implementation in Crank's mentat_sse.rs: connection, event parsing, reconnection with backoff, keepalive handling, and event dispatch.

---

## Milestone Goal

Implement `SseSubscriber` in Crank that connects to Mentat's SSE endpoint, parses events, handles reconnection with exponential backoff, and dispatches events to registered handlers.

---

## Tasks

- [x] T1: `SseSubscriber` struct — connection to `GET /api/events/stream` with `Accept: text/event-stream`, `since_id` resume
- [x] T2: SSE parser — parse `id:`, `event:`, `data:` fields, handle double-newline delimiters, multiline data
- [x] T3: Reconnection protocol — store last event ID, exponential backoff (1s → 60s max), reconnect with `?since_id={last_id}`, reset backoff on success
- [x] T4: Keepalive handling — heartbeat events filtered from handler dispatch
- [x] T5: Event dispatch — route parsed events via callback function, 15 typed `MentatEventType` variants
- [x] T6: Error handling — log network/parse errors without crashing, graceful shutdown via watch channel
- [x] T7: Configuration — `SseConfig` with `initial_backoff`, `max_backoff`, `backoff_multiplier`, `connect_timeout`
- [x] T8: Tests — 9 unit tests for parser, event types, config defaults, subscriber construction
- [x] T9: Run full test suite — 401 passed, 0 regressions

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (Crank-side client module)
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: 401 passed, 0 regressions

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank] src/mentat_sse.rs` | SSE subscriber: SseSubscriber, MentatEvent, MentatEventType (15 variants), parse_sse_frame |
| `[crank] src/lib.rs` | Added `pub mod mentat_sse` |
| `[crank] Cargo.toml` | Added `stream` feature to reqwest |
