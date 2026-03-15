# PRD — Governance Integration Tests

**Doc ID:** M-PRD-095
**Priority:** P1
**Phase scope:** Phase 10 — Track D
**Status:** Pending
**Owner:** Mentat
**Platforms:** Mentat (Python/Rust model governance)
**Last updated:** 2026-03-04

**Scope:** Implement 4 integration tests for Mentat's governance workflows: (1) promotion → audit log entry; (2) lineage chain tracking (dataset → feature → model → promotion); (3) model card creation on promotion; (4) event bridge logging of governance events to observability.

---

## Context

Phase 7 and Phase 8 introduced model governance modules (audit-log, lineage, model-cards) and event streaming. These modules are integrated but lack end-to-end tests that verify data flows correctly through the governance pipeline. Integration tests ensure the governance system works as a cohesive whole.

---

## Phase Scope

1. **Test 1: Promotion → Audit Log**
   - Trigger model promotion (via API)
   - Assert audit log entry created with: user, model ID, version, timestamp, action type (promote)
   - Verify entry queries correctly via AuditLogApi

2. **Test 2: Lineage Chain Tracking**
   - Register dataset (version 1)
   - Create feature set from dataset
   - Train model on features
   - Export model (version 1)
   - Promote model (version 1)
   - Query lineage from promotion
   - Assert lineage shows: dataset (v1) → features → model (v1) → promotion

3. **Test 3: Model Card Creation**
   - Trigger promotion with metadata (metric: Sharpe 1.5, max drawdown -5%)
   - Assert model card created with: model ID, version, metrics table, created_at
   - Verify model card accessible via ModelCardApi
   - Test metadata validation (rejects invalid metrics)

4. **Test 4: Event Bridge Logging**
   - Configure event bridge (mock upstream observability)
   - Trigger promotion
   - Assert event published: type=promotion, model_id, version, timestamp
   - Verify event includes full metadata (lineage context, metrics)

---

## Non-goals

- No UI testing of governance pages (Phase 9 M-PRD-081 covers that)
- No database migration testing (assumes DB schema exists)
- No performance testing (integration tests focus on correctness)

---

## Interfaces / Contracts

**Event schema (governance event bridge):**

```json
{
  "type": "model_promotion",
  "model_id": "kelly-v2-2024",
  "version": 1,
  "timestamp": "2026-03-04T12:00:00Z",
  "metrics": {
    "sharpe": 1.5,
    "max_drawdown": -0.05
  },
  "lineage": {
    "dataset_id": "binance-ohlcv-2024",
    "dataset_version": 1,
    "feature_set_id": "kelly-features",
    "model_training_date": "2026-02-15"
  }
}
```

---

## Acceptance Criteria

- 4 integration tests in tests/test_governance_*.py
- All tests pass: `pytest tests/test_governance_*`
- Each test uses real database (or fast in-memory SQLite)
- Audit log entries persist and query correctly
- Lineage chain resolves correctly (no missing links)
- Model cards include all required fields
- Event bridge receives correct event payload
- No SQL injection; all parameters escaped
- Tests clean up state (database reset between tests)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Database state leaks between tests; tests interfere | Use test fixtures with rollback or fresh DB per test |
| Event bridge mock incomplete; real events fail differently | Keep mock in sync with event schema; test with real event producer if available |
| Lineage chain complex; hard to verify correctness | Use visual assertion (print lineage tree); compare to expected structure |

---

## Cross-Repo Work Items

- `[repo: mentat]` Integration tests for governance workflows (promotion→audit, lineage, model-card, event-bridge) in tests/ directory
