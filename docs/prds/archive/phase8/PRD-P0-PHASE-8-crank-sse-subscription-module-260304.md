# PRD — Crank SSE Subscription Module

**Doc ID:** M-PRD-067
**Priority:** P0
**Phase scope:** Phase 8 — Track A
**Status:** Complete
**Owner:** Crank (spec authored by Mentat)
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Specify the SSE client module for Crank's `mentat_client.rs` that subscribes to Mentat's `GET /api/events/stream` endpoint, parses Server-Sent Events, handles reconnection with exponential backoff, and dispatches events to internal handlers.

---

## Context

Phase 7 (M-PRD-057) implemented `GET /api/events/stream` with SSE format, filtering by event type, replay via `since_id`, and 30-second keepalive. Crank needs an SSE client module in Rust to consume this stream for real-time reactions: promotion hot-swap, drift alert gating, and retraining proxy triggers.

The cross-repo PRD (M-PRD-065) specified the SSE contract and reconnection protocol. This PRD details the Crank-side implementation requirements.

---

## Requirements

### SSE Client (`SseSubscriber`)

1. **Connection:** HTTP GET to `{mentat_base_url}/api/events/stream?types={filter}` with `Accept: text/event-stream`.
2. **Event parsing:** Parse `id:`, `event:`, `data:` fields per SSE spec. Events delimited by double newline.
3. **Reconnection protocol:**
   - Store last received event `id`
   - On disconnect: exponential backoff (1s → 2s → 4s → ... → 60s max)
   - Reconnect with `?since_id={last_id}` to replay missed events
   - Reset backoff on successful reconnect
4. **Keepalive handling:** Treat `:keepalive` comments as connection health signal. If no keepalive received within 90 seconds, assume disconnect and reconnect.
5. **Event dispatch:** Route parsed events to registered handlers by event type.
6. **Filtering:** Subscribe to specific event types: `promotion.decided`, `drift.alert`, `retrain.completed`, `retrain.failed`.

### Error Handling

- Network errors: log + reconnect with backoff
- Parse errors: log + skip malformed event
- Handler errors: log + continue (never crash the subscriber thread)

### Configuration

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `mentat_url` | `String` | required | Base URL of Mentat API |
| `event_types` | `Vec<String>` | `["promotion.decided", "drift.alert"]` | Event types to subscribe |
| `reconnect_base_ms` | `u64` | `1000` | Initial reconnect delay |
| `reconnect_max_ms` | `u64` | `60000` | Max reconnect delay |
| `keepalive_timeout_ms` | `u64` | `90000` | Keepalive timeout |

---

## Non-goals

- No WebSocket support (SSE is sufficient for unidirectional server-to-client).
- No message queuing or persistence on the Crank side (events are ephemeral signals).
- Not implementing the handlers themselves (that's M-PRD-068).

---

## Interfaces / Contracts

### SSE Wire Format (from Mentat)

```
id:<event_id>
event:<event_type_value>
data:<json_payload>

```

### Event Types Consumed

| EventType | Action |
|-----------|--------|
| `promotion.decided` | Trigger model hot-swap (M-PRD-068) |
| `drift.alert` | Trigger position gating or halt |
| `retrain.completed` | Log, optionally refresh model metadata |
| `retrain.failed` | Log warning |

---

## Acceptance Criteria

- SSE client connects to Mentat `/api/events/stream` and parses events
- Reconnection with `since_id` replays missed events
- Exponential backoff respects configured limits
- Keepalive timeout triggers reconnection
- Handler dispatch works for all 4 subscribed event types
- Parse errors and handler errors are logged but do not crash

---

## Risks

| Risk | Mitigation |
|------|------------|
| Network instability between Crank and Mentat | Exponential backoff + since_id replay |
| Ring buffer overflow (5000 events) on Mentat side | Monitor event volume; Crank reconnects quickly |
| Rust SSE library compatibility | Use `reqwest` + manual SSE parsing or `eventsource-client` crate |

---

## Cross-Repo Work Items

- `[repo: crank]` Implement `SseSubscriber` in `src/mentat_client.rs` or new `src/mentat_sse.rs`
- `[repo: mentat]` M-PRD-066 documents the SSE contract in API_CONTRACT.md
- Depends on: M-PRD-066 (contract hardening)
