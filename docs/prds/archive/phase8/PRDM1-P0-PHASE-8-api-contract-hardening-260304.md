# PRDM1 — API Contract Hardening: Documentation, Route, Integration Tests

**PRD:** `PRD-P0-PHASE-8-api-contract-hardening-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers API_CONTRACT.md updates for Phase 7 endpoints, new POST /api/retraining/requests route, optimal-split response documentation, and integration test module.

---

## Milestone Goal

Close all API documentation gaps from Phase 7, add the missing retraining create endpoint, and create integration tests validating endpoint response shapes.

---

## Tasks

- [x] T1: Update `docs/API_CONTRACT.md` quick reference table — add 13 Phase 7 endpoint rows (3 SSE, 8 governance, POST retraining create, optimal-split note)
- [x] T2: Add SSE Streaming section to API_CONTRACT.md — document `GET /api/events/stream`, `/events/history`, `/events/types` with request params, response format, reconnection protocol, 15 event types
- [x] T3: Add Governance section to API_CONTRACT.md — document all 8 governance endpoints with request/response schemas
- [x] T4: Add `POST /api/retraining/requests` documentation — request body (model_id, strategy_id, reason, priority, details), response shape
- [x] T5: Add optimal-split response schema documentation — `POST /api/exec-algos/optimal-split` response fields
- [x] T6: Add `POST /api/retraining/requests` route to `src/mentat/api/app.py` — `CreateRetrainingBody` model, create `RetrainingRequest`, call `queue.submit()`, return dict
- [x] T7: Create `tests/test_api_integration_shapes.py` — validate response shapes for: health, events/types, retraining create/list, governance model-cards, governance audit-log (8 tests)
- [x] T8: Run full test suite — 1018 passed, 0 regressions

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (API surface only)
- [x] export + ingestion validation: Integration tests validate response shapes
- [x] parity test pass/fail: 1018 passed, 0 regressions

---

## Artifacts

| File | Description |
|------|-------------|
| `docs/API_CONTRACT.md` | Updated with Phase 7 + retraining create + optimal-split docs |
| `src/mentat/api/app.py` | New `POST /api/retraining/requests` route |
| `tests/test_api_integration_shapes.py` | Integration test module |
