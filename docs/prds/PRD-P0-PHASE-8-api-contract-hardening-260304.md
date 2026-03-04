# PRD — API Contract Hardening & Integration Test Scaffolding

**Doc ID:** M-PRD-066
**Priority:** P0
**Phase scope:** Phase 8 — Track F
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (API)
**Last updated:** 2026-03-04

**Scope:** Harden Mentat API contracts by documenting Phase 7 endpoints (SSE, governance) in API_CONTRACT.md, add the missing `POST /api/retraining/requests` (create) endpoint, document the optimal-split response schema, and create an integration test module that validates endpoint response shapes.

---

## Context

Phase 7 added 11 new API endpoints (3 SSE streaming, 8 governance) but they were not documented in `API_CONTRACT.md`. The `POST /api/retraining/requests` endpoint for creating retraining requests (needed by Crank to proxy drift-triggered retraining) does not exist as a standalone route — only `GET` (list), approve, and reject exist. The optimal-split response schema (`POST /api/exec-algos/optimal-split`) is undocumented. These gaps must be closed before Crank and Crank-Control can reliably consume the APIs.

---

## Phase Scope

### API_CONTRACT.md Updates

1. **Quick reference table:** Add 13 new rows for Phase 7 endpoints (3 SSE + 8 governance + `POST /api/retraining/requests` + optimal-split doc note).
2. **SSE Streaming section:** Document `GET /api/events/stream`, `GET /api/events/history`, `GET /api/events/types` — request params, response format, reconnection protocol, event types (15).
3. **Governance section:** Document all 8 governance endpoints — audit-log, lineage chain/graph, model-cards (list/detail/upsert), promotion-decisions (list/detail).
4. **Retraining create:** Document `POST /api/retraining/requests` — request body (`model_id`, `strategy_id`, `reason`, `priority`, `details`), response shape.
5. **Optimal-split response:** Document `POST /api/exec-algos/optimal-split` response schema (`total_size`, `n_slices`, `kyle_lambda`, `optimal_slice_sizes`, `expected_total_impact_bps`, `naive_impact_bps`, `impact_savings_bps`).

### New Route

- `POST /api/retraining/requests` — accepts `CreateRetrainingBody(model_id, strategy_id, reason, priority, details)`, creates `RetrainingRequest`, calls `queue.submit()`, returns request dict.

### Integration Test Module

- `tests/test_api_integration_shapes.py` — validates response shapes for key endpoints:
  - `GET /api/health` — keys: `status`, `version`, `models_dir`, `models_dir_accessible`
  - `GET /api/events/types` — keys: `types` (list of strings)
  - `POST /api/retraining/requests` — keys: `request_id`, `model_id`, `status`, `reason`, `priority`
  - `GET /api/retraining/requests` — returns list
  - `GET /api/governance/model-cards` — returns list
  - `GET /api/governance/audit-log` — keys: `entries`, `count`

---

## Non-goals

- No new business logic — only documentation, one thin API route, and shape tests.
- No changes to SSE/governance implementation (Phase 7 code is stable).
- No performance testing or load testing.

---

## Interfaces / Contracts

### POST /api/retraining/requests

**Request:**
```json
{
  "model_id": "string (required)",
  "strategy_id": "string (default '')",
  "reason": "string (default 'manual'): performance_degradation|prediction_drift|consecutive_losses|manual",
  "priority": "string (default 'normal'): low|normal|high|critical",
  "details": "object (default {})"
}
```

**Response:** `200 OK`
```json
{
  "request_id": "uuid",
  "model_id": "string",
  "strategy_id": "string",
  "reason": "string",
  "status": "pending_approval",
  "priority": "string",
  "created_at": "ISO8601",
  "approved_at": null,
  "approved_by": null,
  "completed_at": null,
  "details": {}
}
```

---

## Acceptance Criteria

- API_CONTRACT.md includes all Phase 7 endpoints with request/response schemas
- `POST /api/retraining/requests` route exists and creates pending_approval requests
- Optimal-split response schema documented
- Integration test module validates response shapes for ≥6 endpoints
- All existing tests pass (0 regressions)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Documenting response shapes that drift from implementation | Integration tests validate shapes automatically |
| New route conflicts with existing routes | POST vs GET on same path is standard REST; FastAPI handles this |

---

## Cross-Repo Work Items

- `[repo: crank]` Crank `mentat_client.rs` can now call `POST /api/retraining/requests` for drift-triggered retraining
- `[repo: crank-control]` Crank-Control can reference API_CONTRACT.md for all SSE/governance endpoint schemas
