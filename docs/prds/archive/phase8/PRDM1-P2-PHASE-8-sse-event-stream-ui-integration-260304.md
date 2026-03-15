# PRDM1 — SSE Event Stream UI Integration: Hook, Toasts, Auto-Refresh, Event Panel

**PRD:** `PRD-P2-PHASE-8-sse-event-stream-ui-integration-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers EventSource client hook, toast notifications, auto-refresh on events, and event log panel for Crank-Control.

---

## Milestone Goal

Integrate Mentat's SSE event stream into Crank-Control for real-time updates, notifications, and automatic data refresh.

---

## Tasks

- [x] T1: `useEventStream` React hook — singleton EventSource connecting to `GET /api/events/stream`, provides `{ connected, lastEvent, subscribe() }`
- [x] T2: Reconnection handling — store last event ID, reconnect with `?since_id={last_id}`, cleanup on unmount
- [x] T3: Toast notifications — display toasts for critical events: drift.alert, promotion.decided, promotion.rolled_back, retrain.completed, retrain.failed
- [x] T4: Toast configuration — auto-dismiss 8s, click-to-navigate to relevant page, rate limiting
- [x] T5: Auto-refresh wiring — pages subscribe to relevant events, refresh data on receive, debounce max 1 per 5s
- [x] T6: Auto-refresh page mapping — audit-log (all), retraining (retrain.*), promotion-history (promotion.*), execution-quality (trade.*), model-cards (model.exported)
- [x] T7: Event log panel — slide-out panel from header icon, chronological event list (max 100), type filter, click-to-navigate
- [x] T8: Unread badge — badge on header icon showing unread event count
- [x] T9: Graceful degradation — pages work with manual refresh when SSE unavailable
- [x] T10: Tests — hook unit tests, toast display tests, auto-refresh debounce tests

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (UI integration only)
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: Hook, toast, and auto-refresh tests

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank-control] hooks/useEventStream.ts` | Singleton SSE hook |
| `[crank-control] components/EventToast.tsx` | Toast notification component |
| `[crank-control] components/EventLogPanel.tsx` | Slide-out event log panel |
| `[crank-control] tests/sse/` | SSE integration tests |

---

## Actual State (2026-03-15)

SSE hook exists as `useMentatEventsStream` (not `useEventStream`). Events page with
type badges and connection status implemented. Key gaps carried to follow-up PRD:
- **Toast→event wiring missing**: Toast infrastructure exists (ToastProvider, useToast)
  but no integration between SSE events and toast notifications.
- **Auto-refresh not wired**: Manual refresh buttons exist on pages but no event-driven
  auto-refresh from SSE.
- **Header event panel missing**: Events visible only as full page, no slide-out panel.
- **Unread badge missing**: No header icon badge for new events.

See: PRD-P0-PHASE-13-cross-repo-completion-260315.md
