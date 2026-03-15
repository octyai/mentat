# PRD — Events Page Live SSE Event Log

**Doc ID:** M-PRD-081
**Priority:** P1
**Phase scope:** Phase 9 — Track D
**Status:** Complete
**Owner:** Crank-Control
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Replace EmptyState placeholder in `app/events/page.tsx` with live SSE event log UI. Integrate `streamManager.ts` to subscribe to `/api/events/stream`, display incoming events in a sortable table, show connection status (connected/reconnecting/disconnected), and auto-scroll on new events.

---

## Context

Phase 8 added SSE infrastructure to Mentat and Crank-Control scaffolding. The events page currently shows only "No events" placeholder. Phase 9 implements the full event viewer, displaying promotion events, model changes, retraining requests, and other governance events in real-time.

---

## Phase Scope

1. **Event table:** Columns: timestamp, event_type, source_model_id, details, severity (error/warn/info)
2. **Live updates:** useEffect subscribes to streamManager, appends new events to state
3. **Connection status:** Badge showing "Connected", "Reconnecting...", or "Disconnected"
4. **Sorting:** Client-side sort by timestamp (newest first by default)
5. **Auto-scroll:** New events scroll into view
6. **Cleanup:** Unsubscribe on component unmount

---

## Non-goals

- No event filtering or search (Phase 10 enhancement)
- No persistent event storage (SSE is ephemeral)
- No webhook replay or event re-delivery

---

## Interfaces / Contracts

Consumes `/api/events/stream` (Phase 7/8 API).

---

## Acceptance Criteria

- Events page renders live event table with 6+ columns
- Connection status badge reflects SSE state
- New events append to table in real-time
- Oldest events can be removed after 1000+ (memory guard)
- Manual disconnect/reconnect button works
- Integration test simulates SSE events; verifies rendering within 500ms

---

## Risks

| Risk | Mitigation |
|------|------------|
| SSE connection drops; user loses visibility | Reconnect badge shows status; manual reconnect available |
| Event table grows unbounded; browser memory issue | Trim to last 1000 events on memory pressure |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Event table UI in app/events/page.tsx
