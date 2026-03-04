# PRDM2 — Model A/B Testing: API + Strategy Roles

**PRD:** `PRD-P0-PHASE-4-model-ab-testing-260303.md`
**Doc ID:** M-PRD-035 / M2
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM2 covers the **REST API** for A/B testing (POST/GET/DELETE endpoints), **strategy registry role tracking** (`set_ab_role`, `list_by_role`), **bundle type validation** (AB_TEST in BundleType enum and REQUIRED_FILES), and **module exports** (discovery update). Assumes PRDM1 (statistical engine, orchestrator, registry) is complete.

---

## Tasks

- [x] T1: `src/mentat/api/app.py` — Four A/B test endpoints: POST /api/ab-tests (create and run test; return 201 with ABTestResult); GET /api/ab-tests (list tests; optional filters: champion_model_id, challenger_model_id, limit, offset; return 200 with list); GET /api/ab-tests/{test_id} (get single test; return 200 or 404); DELETE /api/ab-tests/{test_id} (delete test; return 204 or 404)
- [x] T2: `src/mentat/inference/registry.py` — Add `ab_role` field (Optional[Literal["champion", "challenger"]]) to strategy record; `set_ab_role(strategy_id, model_id, role)` updates strategy with (model_id, role) pair; `list_by_role(model_id, role)` returns all strategies where (model_id, role) matches; handle missing strategy with KeyError
- [x] T3: `src/mentat/export/artifact_schema.py` — Add `AB_TEST` to BundleType enum; add entry to REQUIRED_FILES: BundleType.AB_TEST → ["ab_test_result.json", "champion_metrics.json", "challenger_metrics.json", "stat_test_result.json"]; update `validate_bundle()` to check AB_TEST type
- [x] T4: `src/mentat/backtest/__init__.py` — Ensure AB_TEST classes exported; update docstring to include A/B testing
- [x] T5: API discovery — update `/api/discovery` response to include `/api/ab-tests` endpoints (POST, GET, DELETE)

---

## Tests (27 tests in `tests/test_ab_test.py` — PRDM2 scope)

### A/B Test API endpoints (T1)

- [x] test_post_ab_test_creates_test — POST /api/ab-tests with valid config returns 201; response includes test_id, created_at, results
- [x] test_post_ab_test_runs_both_models — Test execution loads and runs both champion and challenger models
- [x] test_post_ab_test_missing_champion_model — POST with nonexistent champion_model_id returns 404
- [x] test_post_ab_test_missing_challenger_model — POST with nonexistent challenger_model_id returns 404
- [x] test_post_ab_test_invalid_config — POST with missing required field (e.g., metric) returns 400
- [x] test_post_ab_test_insufficient_trades — POST with data producing < min_trades trades returns 422
- [x] test_get_ab_tests_list — GET /api/ab-tests returns 200 with list of all tests
- [x] test_get_ab_tests_filter_by_champion — GET /api/ab-tests?champion_model_id=X filters results
- [x] test_get_ab_tests_filter_by_challenger — GET /api/ab-tests?challenger_model_id=X filters results
- [x] test_get_ab_tests_limit_offset — GET /api/ab-tests?limit=10&offset=20 respects pagination
- [x] test_get_ab_test_by_id — GET /api/ab-tests/{test_id} returns 200 with full ABTestResult
- [x] test_get_ab_test_by_id_not_found — GET /api/ab-tests/{nonexistent} returns 404
- [x] test_delete_ab_test — DELETE /api/ab-tests/{test_id} returns 204; test no longer retrievable
- [x] test_delete_ab_test_not_found — DELETE /api/ab-tests/{nonexistent} returns 404

### Strategy registry role tracking (T2)

- [x] test_set_ab_role_champion — `set_ab_role(strategy_id, model_id, "champion")` sets champion role
- [x] test_set_ab_role_challenger — `set_ab_role(strategy_id, model_id, "challenger")` sets challenger role
- [x] test_set_ab_role_override — Calling `set_ab_role` again overwrites previous role
- [x] test_set_ab_role_missing_strategy — `set_ab_role` on nonexistent strategy raises KeyError
- [x] test_list_by_role_champion — `list_by_role(model_id, "champion")` returns all strategies where model_id is champion
- [x] test_list_by_role_challenger — `list_by_role(model_id, "challenger")` returns all strategies where model_id is challenger
- [x] test_list_by_role_empty — `list_by_role(unused_model_id, "champion")` returns empty list

### Bundle type and validation (T3)

- [x] test_bundletype_ab_test_enum_exists — BundleType.AB_TEST is defined and equals "ab_test"
- [x] test_required_files_ab_test_defined — REQUIRED_FILES[BundleType.AB_TEST] equals 4 expected JSON files
- [x] test_validate_bundle_ab_test_success — Bundle with AB_TEST type and all 4 required files passes validation
- [x] test_validate_bundle_ab_test_missing_file — Bundle missing one required file fails validation with clear error message

---

## Definition of Done

- [x] dataset contract changes: N/A (A/B tests aggregate existing metrics; no new features or labels)
- [x] feature contract changes: N/A (A/B tests stateless w.r.t. feature vectors)
- [x] export + ingestion validation: AB_TEST bundle type validated; all 4 JSON files required and checked
- [x] parity test pass/fail: all 27 PRDM2 tests pass; full existing test suite (including PRDM1 32 tests) runs with 0 regressions; total 59 new tests passing

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/api/app.py` | POST/GET/DELETE /api/ab-tests endpoints with full error handling |
| `src/mentat/inference/registry.py` | set_ab_role, list_by_role methods; ab_role field on strategy records |
| `src/mentat/export/artifact_schema.py` | BundleType.AB_TEST enum + REQUIRED_FILES validation + validate_bundle() update |
| `src/mentat/backtest/__init__.py` | Exports A/B testing classes; updated docstring |
| API discovery response | `/api/ab-tests` endpoints registered in discovery metadata |
| `tests/test_ab_test.py` | 27 additional tests for PRDM2 scope (API, registry roles, bundle validation) |
