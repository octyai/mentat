# PRD: Cross-Repo Completion — Gaps from Phase 7-8 Audit

**ID:** M-PRD-121
**Priority:** P0
**Phase scope:** Phase 13 — Cross-Repo Completion
**Status:** Pending
**Date:** 2026-03-15

---

## Context

Audit of Phases 7-8 cross-repo PRDs against actual Crank and Crank-Control implementations
(2026-03-15) revealed incomplete items. This PRD consolidates all gaps into a single
actionable spec. Original PRDs archived to `docs/prds/archive/phase{7,8}/` with
"Actual State" annotations.

**Source PRDs:**
- M-PRD-065 (Phase 7 cross-repo streaming + governance)
- M-PRD-068 (Phase 8 promotion hot-swap + retraining proxy)
- M-PRD-069 (Phase 8 quantitative API wiring)
- M-PRD-074 (Phase 8 SSE event stream UI)

---

## Track A — Crank: Governance API Consumption (from M-PRD-065)

**Status:** Not started — zero governance endpoints consumed.

Crank's `mentat_client.rs` has no methods for any `/api/governance/*` endpoints.
Mentat exposes 8 governance REST endpoints (audit log, lineage, model cards, promotion
decisions) via Phase 7 implementation. Crank-Control governance pages exist and fetch
data via proxy, but Crank itself does not consume governance data.

### Items

| # | Item | Owner | Priority |
|---|------|-------|----------|
| A1 | Add `get_audit_log()` method to mentat_client.rs | Crank | P1 |
| A2 | Add `get_lineage_chain()` method to mentat_client.rs | Crank | P1 |
| A3 | Add `get_model_card()` method to mentat_client.rs | Crank | P2 |
| A4 | Wire governance data into Crank logging/alerting where relevant | Crank | P2 |

**Decision needed:** Crank may not need direct governance API consumption if CC handles all
governance UI. Evaluate whether Crank needs governance data for trading decisions (e.g.,
refusing to trade with a model that has no model card). If not, mark Track A as deferred.

---

## Track B — Crank: Promotion Hot-Swap Hardening (from M-PRD-068)

**Status:** Partially implemented. Core handler works; safety mechanisms missing.

**Current state:** `try_hot_swap_model()` in `inference.rs` checks ONNX file existence
and triggers reload. No feature contract validation, no rollback, no deduplication.

### Items

| # | Item | Owner | Priority |
|---|------|-------|----------|
| B1 | Feature contract validation on hot-swap: download model metadata via `GET /api/models/{id}`, verify feature names/order/normalization match current FeaturePipe config | Crank | P0 |
| B2 | Rollback mechanism: if new model fails first N inferences or exceeds error threshold, revert to previous ONNX session | Crank | P1 |
| B3 | Retraining request deduplication: track pending request IDs locally, skip if already submitted for same model+reason within cooldown window | Crank | P1 |

**Risk:** B1 is P0 because loading an incompatible model silently corrupts inference output.
Without validation, a model trained on different features could produce garbage scores that
pass float sanitization (finite but meaningless).

---

## Track C — Crank: Optimal-Split Execution Wiring (from M-PRD-069)

**Status:** Client stubs exist. Not integrated.

**Current state:** `mentat_client.rs` has `OptimalSplitRequest`, `OptimalSplitResponse`,
and `optimal_split()` async method. 2 serde tests. No call site anywhere in the trading loop.

### Items

| # | Item | Owner | Priority |
|---|------|-------|----------|
| C1 | Add config fields: `mentat_optimal_split_enabled`, `mentat_optimal_split_min_size`, `mentat_optimal_split_max_slices` | Crank | P1 |
| C2 | Wire `optimal_split()` into order executor: when enabled and order size exceeds threshold, call API and execute slices with inter-slice delay | Crank | P1 |
| C3 | Add integration test: mock Mentat returns 3 slices, executor places 3 orders with delays | Crank | P1 |

**Decision needed:** Evaluate whether optimal-split adds value at current trading volumes.
If order sizes are small relative to book depth, this may be premature optimization.

---

## Track D — Crank-Control: SSE Event-Driven UI (from M-PRD-074)

**Status:** Infrastructure exists. Wiring incomplete.

**Current state:** `useMentatEventsStream` hook functional, events page with type badges
works, toast infrastructure (ToastProvider, useToast) exists. But events and toasts are
not connected, pages don't auto-refresh on events, no header panel.

### Items

| # | Item | Owner | Priority |
|---|------|-------|----------|
| D1 | Wire SSE events to toast notifications: drift.alert → warning toast, promotion.decided → info toast, retrain.failed → error toast | CC | P1 |
| D2 | Auto-refresh wiring: pages subscribe to relevant event types, debounced refresh on receive (max 1/5s) | CC | P2 |
| D3 | Header event panel: slide-out panel from header icon, chronological list (max 100), type filter | CC | P2 |
| D4 | Unread badge: badge on header icon showing count of events since last panel open | CC | P2 |

---

## Dependency Graph

```
Track A (Governance API): Independent, decision gate
Track B (Hot-Swap):       B1 first (P0), then B2 + B3
Track C (Optimal-Split):  Independent, decision gate
Track D (SSE UI):         D1 first (P1), then D2-D4
```

---

## Success Criteria

- B1: Hot-swap validates feature contract before loading; incompatible model rejected with log
- B2: Failed model triggers automatic rollback within 30s
- B3: Duplicate retraining requests suppressed within 5-minute cooldown
- C2: Orders above threshold split into N slices per API response
- D1: Critical SSE events produce visible toast notifications

---

## Cross-Repo Links

| Repo | Related Files |
|------|---------------|
| Crank | `src/exchange/inference.rs`, `src/exchange/mentat_client.rs`, `src/exchange/execution_safeguards.rs`, `src/config.rs` |
| Crank-Control | `src/app/events/useMentatEventsStream.ts`, `src/components/ui/Toast.tsx` |
| Mentat | APIs already implemented (Phase 6-7). No Mentat code changes needed. |
