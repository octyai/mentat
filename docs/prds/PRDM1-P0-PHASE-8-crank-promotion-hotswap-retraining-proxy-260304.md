# PRDM1 — Promotion Hot-Swap & Retraining Proxy: Event Handlers

**PRD:** `PRD-P0-PHASE-8-crank-promotion-hotswap-retraining-proxy-260304.md`
**Status:** Planned
**Last updated:** 2026-03-04

> PRDM1 covers two SSE event handlers: promotion hot-swap (download + validate + atomic swap of ONNX model) and retraining proxy (POST /api/retraining/requests on local drift).

---

## Milestone Goal

Implement promotion hot-swap handler and retraining proxy in Crank, enabling zero-downtime model updates and centralized retraining orchestration.

---

## Tasks

- [ ] T1: Promotion handler — listen for `promotion.decided` with `action: "promoted"` and `auto_promoted: true`
- [ ] T2: Model download — fetch new model metadata via `GET /api/models/{challenger_id}`, download ONNX + feature config
- [ ] T3: Feature contract validation — verify feature names, order, normalization match current config
- [ ] T4: Atomic swap — read-write lock on inference session, acquire write lock for swap, readers use read lock
- [ ] T5: Rollback — revert to previous model if new model fails validation or first N inferences
- [ ] T6: Retraining proxy — on local drift detection, call `POST /api/retraining/requests` with model_id, strategy_id, reason, priority, details
- [ ] T7: Deduplication — track pending requests locally, don't re-request for same model
- [ ] T8: Outcome monitoring — subscribe to `retrain.completed` / `retrain.failed` to track result
- [ ] T9: Tests — unit tests for validation, swap, rollback, proxy, deduplication

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None (validation only, no changes)
- [ ] training + evaluation outputs: N/A (Crank-side handlers)
- [ ] export + ingestion validation: Feature contract validation before swap
- [ ] parity test pass/fail: Unit tests for handlers

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank] src/mentat_client.rs` | Promotion handler + retraining proxy |
| `[crank] tests/test_promotion_hotswap.rs` | Unit tests |
