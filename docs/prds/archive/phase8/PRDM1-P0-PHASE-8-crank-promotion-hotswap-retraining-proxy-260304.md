# PRDM1 — Promotion Hot-Swap & Retraining Proxy: Event Handlers

**PRD:** `PRD-P0-PHASE-8-crank-promotion-hotswap-retraining-proxy-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers two SSE event handlers: promotion hot-swap (detect ONNX file for promoted model) and retraining proxy (POST /api/retraining/requests on drift detection).

---

## Milestone Goal

Implement promotion hot-swap handler and retraining proxy in Crank, enabling event-driven model updates and centralized retraining orchestration.

---

## Tasks

- [x] T1: Promotion handler — listen for `promotion.decided` with `action: "promoted"` and `auto_promoted: true` via SSE
- [x] T2: Model hot-swap — `try_hot_swap_model()` checks for ONNX file at expected path, logs readiness for next inference call
- [x] T3: SSE event dispatcher — `handle_mentat_event()` routes events to promotion, drift, retraining, system alert handlers
- [x] T4: Retraining proxy — on `drift.detected` SSE event, call `POST /api/retraining/requests` with model_id, strategy_id, reason=prediction_drift, priority=high
- [x] T5: Configuration — `mentat_sse_enabled`, `mentat_retraining_proxy_enabled`, `mentat_retraining_strategy_id` in MlConfig
- [x] T6: SSE subscriber spawn — `spawn_mentat_sse_subscriber()` replaces `spawn_promotion_poller()` when SSE enabled
- [x] T7: Legacy fallback — `spawn_promotion_poller()` preserved for when SSE is disabled
- [x] T8: Main.rs wiring — SSE subscriber spawned when `mentat_sse_enabled = true`, falls back to poller otherwise
- [x] T9: Run full test suite — 401 passed, 0 regressions

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None (validation only, no changes)
- [x] training + evaluation outputs: N/A (Crank-side handlers)
- [x] export + ingestion validation: ONNX file presence check before hot-swap
- [x] parity test pass/fail: 401 passed, 0 regressions

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank] src/inference.rs` | handle_mentat_event, try_hot_swap_model, spawn_mentat_sse_subscriber |
| `[crank] src/config.rs` | MlConfig: mentat_sse_enabled, mentat_retraining_proxy_enabled, mentat_retraining_strategy_id |
| `[crank] src/main.rs` | SSE subscriber spawn logic with poller fallback |

---

## Actual State (2026-03-15)

Core SSE handlers and retraining proxy implemented. Key gaps carried to follow-up PRD:
- **Hot-swap lacks feature contract validation**: PRD requires model metadata download and
  feature name/order/normalization verification. Crank uses file-existence check only.
- **No rollback mechanism**: PRD specifies rollback if new model fails validation or first
  N inferences. Not implemented — stateless ONNX reload design used instead.
- **Retraining proxy lacks deduplication**: Each drift.detected event fires a new request.
  PRD expected local pending-request tracking to prevent duplicates.

See: PRD-P0-PHASE-13-cross-repo-completion-260315.md
