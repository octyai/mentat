# PRD — Promotion Hot-Swap & Retraining Proxy

**Doc ID:** M-PRD-068
**Priority:** P0
**Phase scope:** Phase 8 — Track A
**Status:** Partial (archived 2026-03-15)
**Owner:** Crank (spec authored by Mentat)
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Define two SSE event handlers for Crank: (1) promotion hot-swap — on `promotion.decided` with `action: "promoted"`, download and swap the new ONNX model without restart; (2) retraining proxy — on local drift detection, call `POST /api/retraining/requests` to request retraining from Mentat.

---

## Context

M-PRD-067 implements the SSE subscription module. This PRD specifies two key handlers that consume SSE events:

1. **Promotion hot-swap:** When Mentat promotes a new champion model, Crank should automatically swap its loaded ONNX artifact without requiring a restart. This enables zero-downtime model updates.

2. **Retraining proxy:** When Crank detects local drift (via its own metrics), it should proxy the retraining request to Mentat via `POST /api/retraining/requests` (M-PRD-066) rather than running retraining locally.

---

## Requirements

### Promotion Hot-Swap Handler

1. **Trigger:** SSE event `promotion.decided` with `action: "promoted"` and `auto_promoted: true`.
2. **Validation flow:**
   a. Extract `model_id` and `challenger_id` from event payload.
   b. Download new model metadata via `GET /api/models/{challenger_id}`.
   c. Download new ONNX artifact and feature config.
   d. Verify feature contract compatibility (feature names, order, normalization match current config).
   e. If compatible: atomic swap of ONNX runtime session.
   f. If incompatible: log error, keep current model, emit alert.
3. **Atomicity:** Use read-write lock on the inference session. During swap: acquire write lock, replace session, release lock. Readers (inference calls) acquire read lock.
4. **Rollback:** If new model fails validation or first N inferences, rollback to previous model.

### Retraining Proxy

1. **Trigger:** Crank's local drift detection flags a model for retraining.
2. **Action:** Call `POST /api/retraining/requests` with:
   ```json
   {
     "model_id": "<affected_model>",
     "strategy_id": "<active_strategy>",
     "reason": "prediction_drift",
     "priority": "high",
     "details": {
       "source": "crank_local_drift",
       "drift_metrics": { ... }
     }
   }
   ```
3. **Deduplication:** Track pending requests locally. Don't re-request if one is already pending for the same model.
4. **Monitoring:** Subscribe to `retrain.completed` / `retrain.failed` to track outcome.

---

## Non-goals

- No retraining execution in Crank (all retraining happens in Mentat).
- No multi-model hot-swap (one model at a time).
- No A/B test orchestration from Crank side.

---

## Interfaces / Contracts

### SSE Event: `promotion.decided`

```json
{
  "model_id": "champion_model",
  "challenger_id": "new_model_v2",
  "action": "promoted",
  "auto_promoted": true,
  "metrics": {
    "champion_sharpe": 1.2,
    "challenger_sharpe": 1.8
  }
}
```

### POST /api/retraining/requests (Mentat)

Request and response as documented in M-PRD-066 / API_CONTRACT.md.

---

## Acceptance Criteria

- On `promotion.decided` with `auto_promoted: true`, Crank downloads and validates new model
- Feature contract validation prevents incompatible model loads
- Atomic swap uses read-write lock with zero inference downtime
- Retraining proxy calls `POST /api/retraining/requests` on local drift
- Deduplication prevents duplicate retraining requests
- Rollback works if new model fails validation

---

## Risks

| Risk | Mitigation |
|------|------------|
| Feature contract mismatch after promotion | Validate before swap; reject incompatible models |
| Network failure during model download | Retry with backoff; keep current model on failure |
| Race condition during hot-swap | Read-write lock ensures safe concurrent access |

---

## Cross-Repo Work Items

- `[repo: crank]` Implement promotion handler and retraining proxy in `mentat_client.rs`
- `[repo: mentat]` M-PRD-066 ensures `POST /api/retraining/requests` exists
- Depends on: M-PRD-067 (SSE subscription module)
