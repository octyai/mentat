# PRDM2: API Endpoints + Dry-Run Validation (M-PRD-032)

**Milestone goal:** Expose strategy registry via REST API and add dry-run validation for artifact integrity checking.

## Tasks

- [x] **T1:** `GET /api/strategies` (list, filter by status). Files: `src/mentat/api/app.py`. Tests: 3. Pass.
- [x] **T2:** `GET /api/strategies/{id}` (detail). Files: `src/mentat/api/app.py`. Tests: 2. Pass.
- [x] **T3:** `POST /api/strategies/{id}/activate` (status transition). Files: `src/mentat/api/app.py`. Tests: 2. Pass.
- [x] **T4:** `validate_strategy()` dry-run pipeline. Files: `src/mentat/inference/dry_run.py` (new). Tests: 2 in `tests/test_strategy_validation.py`. Pass.
- [x] **T5:** `POST /api/strategies/{id}/validate` endpoint. Files: `src/mentat/api/app.py`. Tests: 1. Pass.

## Definition of Done

All 5 tasks complete, 10 tests passing, no regressions.
