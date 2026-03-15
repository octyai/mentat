# PRD — SSE Event Stream UI Integration (Crank-Control)

**Doc ID:** M-PRD-074
**Priority:** P2
**Phase scope:** Phase 8 — Track F
**Status:** Partial (archived 2026-03-15)
**Owner:** Crank-Control (spec authored by Mentat)
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Integrate Mentat's SSE event stream into Crank-Control for real-time updates: EventSource client hook, toast notifications for important events, auto-refresh on data-changing events, and event log panel.

---

## Context

Phase 7 (M-PRD-057) implemented `GET /api/events/stream` with SSE format. Phase 8 adds several new UI pages (governance, execution, drift). These pages should update automatically when relevant events occur, rather than requiring manual refresh. Additionally, important events (drift alerts, promotion decisions, retraining completions) should show toast notifications.

---

## Requirements

### 1. EventSource Client Hook (`useEventStream`)

- React hook wrapping browser `EventSource` API
- Connects to `GET /api/events/stream?types={subscribed_types}`
- Handles reconnection with `since_id` (stores last event ID in memory)
- Provides: `{ connected, lastEvent, subscribe(eventType, handler) }`
- Singleton pattern: one SSE connection shared across all components
- Cleanup on unmount (close connection if no subscribers remain)

### 2. Toast Notifications

- Display toast for high-priority events:
  | Event Type | Toast Level | Message |
  |------------|-------------|---------|
  | `drift.alert` (severity=critical) | Error | "Critical drift detected for {model_id}" |
  | `drift.alert` (severity=warning) | Warning | "Drift warning for {model_id}" |
  | `promotion.decided` | Success | "Model {challenger_id} promoted to champion" |
  | `promotion.rolled_back` | Warning | "Model {model_id} promotion rolled back" |
  | `retrain.completed` | Success | "Retraining completed for {model_id}" |
  | `retrain.failed` | Error | "Retraining failed for {model_id}" |
- Toast auto-dismiss after 8 seconds (configurable)
- Click toast to navigate to relevant page

### 3. Auto-Refresh on Events

- Pages subscribe to relevant event types and refresh data:
  | Page | Subscribed Events | Action |
  |------|-------------------|--------|
  | Audit Log (`/governance/audit-log`) | All events | Refresh table |
  | Retraining (`/retraining`) | `retrain.*` | Refresh request list |
  | Promotion History (`/promotion-history`) | `promotion.*` | Refresh timeline |
  | Execution Metrics (`/execution-quality`) | `trade.ingested`, `trade.settled` | Refresh metrics |
  | Model Cards (`/governance/model-cards`) | `model.exported` | Refresh card list |
- Debounce refreshes (max 1 refresh per 5 seconds per page)

### 4. Event Log Panel

- Slide-out panel (accessible from header icon) showing real-time event stream
- Chronological list: timestamp, event type badge, summary, model_id
- Filter by event type
- Max 100 events in view (FIFO)
- Click event to navigate to relevant page
- Badge on icon showing unread event count

---

## Non-goals

- No WebSocket support (SSE is sufficient).
- No event persistence in browser (events are ephemeral; use audit log for history).
- No custom event subscriptions per user (all users see same events).

---

## Interfaces / Contracts

### GET /api/events/stream (Mentat)

SSE format as documented in API_CONTRACT.md (M-PRD-066).

### GET /api/events/types (Mentat)

Returns list of all event types for filter dropdowns.

### GET /api/events/history (Mentat)

Returns recent events for initial page load (before SSE connects).

---

## Acceptance Criteria

- `useEventStream` hook connects to SSE and receives events
- Reconnection with `since_id` works (no missed events)
- Toast notifications appear for specified event types
- Pages auto-refresh on relevant events (debounced)
- Event log panel shows real-time event stream with filtering
- Singleton SSE connection (not one per component)
- Graceful degradation when SSE unavailable (pages still work with manual refresh)

---

## Risks

| Risk | Mitigation |
|------|------------|
| SSE connection drops frequently | Automatic reconnection with since_id replay |
| Too many toasts overwhelm user | Rate-limit toasts; group similar events |
| Auto-refresh causes flickering | Debounce; merge data rather than full re-render |
| Browser EventSource max connections (6 per origin) | Singleton pattern ensures 1 connection |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Implement SSE hook, toasts, auto-refresh, event panel
- `[repo: mentat]` SSE endpoint stable from Phase 7 (M-PRD-057); documented in M-PRD-066
- Depends on: M-PRD-070, M-PRD-071, M-PRD-072, M-PRD-073 (UI pages must exist first)
