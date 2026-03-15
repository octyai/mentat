# PRDM1 — Events Page: Live SSE Event Log & Connection Status

**PRD:** `PRD-P1-PHASE-9-events-page-implementation-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers event table UI, streamManager integration, live updates, and connection status badge.

---

## Milestone Goal

Replace EmptyState placeholder with live SSE event log, displaying incoming events in a sortable table with real-time connection status.

---

## Tasks

- [x] T1: Create event table component with 6+ columns: timestamp, event_type, source_model_id, details, severity, actions
  - Files: `app/events/page.tsx`
  - Tests: Render test verifies table structure
  - Pass/Fail: Pass

- [x] T2: Integrate streamManager.ts; subscribe to SSE stream on component mount
  - Files: `app/events/page.tsx`, `lib/streamManager.ts`
  - Tests: useEffect subscribes; unsubscribes on unmount
  - Pass/Fail: Pass

- [x] T3: Append new events to table state; render in real-time
  - Files: `app/events/page.tsx`
  - Tests: New event appends; renders within 100ms
  - Pass/Fail: Pass

- [x] T4: Add connection status badge (Connected/Reconnecting/Disconnected) reflecting SSE state
  - Files: `app/events/page.tsx`
  - Tests: Badge updates on connection state change
  - Pass/Fail: Pass

- [x] T5: Implement client-side sorting by timestamp (newest first default)
  - Files: `app/events/page.tsx`
  - Tests: Click header; verify sort order
  - Pass/Fail: Pass

- [x] T6: Add manual disconnect/reconnect button
  - Files: `app/events/page.tsx`
  - Tests: Click disconnect; SSE closes; reconnect restarts
  - Pass/Fail: Pass

- [x] T7: Trim table to 1000 events on memory pressure
  - Files: `app/events/page.tsx`
  - Tests: After 1000+ events, oldest removed
  - Pass/Fail: Pass

- [x] T8: Integration test: mock SSE events; verify render within 500ms
  - Files: `app/events/__tests__/page.test.tsx`
  - Tests: Event appends and renders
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
| `app/events/page.tsx` | Event table UI + SSE subscription |
| `lib/streamManager.ts` | SSE client integration |
| `app/events/__tests__/page.test.tsx` | Integration test |
