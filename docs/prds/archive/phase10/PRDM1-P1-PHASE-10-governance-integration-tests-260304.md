# PRDM1 — Governance Integration Tests: End-to-End Workflow Validation

**PRD:** `PRD-P1-PHASE-10-governance-integration-tests-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers implementation of 4 integration tests for Mentat's governance workflows: promotion→audit log, lineage chain, model card creation, and event bridge logging.

---

## Milestone Goal

Verify governance workflows work end-to-end: model promotion triggers audit log entry, lineage chain tracks source, model card captures metadata, and events publish to observability system.

---

## Tasks

- [ ] T1: Set up test database (SQLite for local testing)
  - Files: `tests/fixtures/test_db.rs`, `tests/conftest.py` (if pytest)
  - Tests: Database initializes, schema loads, tables created
  - Pass/Fail: Test DB ready for all governance tests

- [ ] T2: Test 1 — Promotion → Audit Log
  - Files: `tests/test_governance_promotion_audit.py`
  - Tests: Trigger promotion; query audit log; verify entry with user, model ID, version, timestamp, action type
  - Pass/Fail: Audit log entry created and queryable

- [ ] T3: Test 2 — Lineage Chain Tracking
  - Files: `tests/test_governance_lineage_chain.py`
  - Tests: Register dataset, create features, train model, export, promote; query lineage from promotion; verify chain: dataset→features→model→promotion
  - Pass/Fail: Lineage resolves correctly; no missing links

- [ ] T4: Test 3 — Model Card Creation
  - Files: `tests/test_governance_model_card.py`
  - Tests: Trigger promotion with metadata (Sharpe, drawdown); verify model card created with all required fields; test metadata validation (reject invalid metrics)
  - Pass/Fail: Model card created and queryable; validation enforced

- [ ] T5: Test 4 — Event Bridge Logging
  - Files: `tests/test_governance_event_bridge.py`
  - Tests: Configure mock event bridge; trigger promotion; capture event; verify event schema (type, model_id, version, timestamp, metrics, lineage)
  - Pass/Fail: Event published with correct payload

- [ ] T6: Add database fixture and teardown (rollback between tests)
  - Files: `tests/conftest.py` or `tests/fixtures/db.rs`
  - Tests: Each test starts with clean DB; cleanup after test
  - Pass/Fail: No state leakage between tests

- [ ] T7: Add assertion helpers for governance checks
  - Files: `tests/governance_assertions.py`
  - Tests: Helpers to verify audit log entries, lineage chains, model cards, events
  - Pass/Fail: All tests use consistent assertion functions

- [ ] T8: Run all 4 governance tests; verify no flakiness
  - Files: All test files
  - Tests: `pytest tests/test_governance_* -v` runs 100x without failures
  - Pass/Fail: All tests pass consistently

- [ ] T9: Add coverage for error paths (promotion fails, DB error, event publish failure)
  - Files: Existing test files + new error path tests
  - Tests: Promotion with invalid metadata, DB unavailable, event bridge unavailable
  - Pass/Fail: Error handling verified; graceful degradation confirmed

- [ ] T10: Document governance test suite
  - Files: `docs/GOVERNANCE_TESTING.md` or README
  - Tests: Manual review; test setup, running, debugging documented
  - Pass/Fail: Documentation complete

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All 4 governance integration tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `tests/fixtures/test_db.rs` or `conftest.py` | Database setup and teardown |
| `tests/test_governance_promotion_audit.py` | Promotion to audit log integration test |
| `tests/test_governance_lineage_chain.py` | Lineage chain tracking integration test |
| `tests/test_governance_model_card.py` | Model card creation integration test |
| `tests/test_governance_event_bridge.py` | Event bridge logging integration test |
| `tests/governance_assertions.py` | Assertion helpers for governance checks |
| `docs/GOVERNANCE_TESTING.md` | Governance test documentation |
