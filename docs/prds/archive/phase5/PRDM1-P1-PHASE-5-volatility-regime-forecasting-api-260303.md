# PRDM1 — Volatility Regime Forecasting API: Service + Endpoints + Tests

**PRD:** [PRD-P1-PHASE-5-volatility-regime-forecasting-api-260303.md](PRD-P1-PHASE-5-volatility-regime-forecasting-api-260303.md)
**Milestone:** 1 of 1
**Doc ID:** M-PRD-040 / M1
**Last updated:** 2026-03-03

---

## Milestone goal

Implement the `VolTransitionService` that loads a trained vol transition model from an artifact bundle, serves predictions via API, and reports calibration metrics. Four new API endpoints under `/api/forecasting/vol-transition/` allow Crank to poll for regime transition probabilities and Crank-Control to display forecast status.

---

## Existing infrastructure

- `src/mentat/backtest/vol_transition.py` — `train_transition_model()`, `calibrate_and_predict()`, `build_vol_transition_bundle()`
- `src/mentat/export/artifact_schema.py` — `BundleType.VOL_TRANSITION`, `ArtifactBundle`
- `src/mentat/export/bundle_validator.py` — `validate_bundle()`
- `src/mentat/api/app.py` — FastAPI app with 78 existing endpoints

---

## Tasks

- [ ] **Task 1:** Create `src/mentat/forecasting/__init__.py`
  - Files: `src/mentat/forecasting/__init__.py`
  - Tests: N/A (module init)
  - Pass/Fail: Pending

- [ ] **Task 2:** Implement `VolTransitionService` class
  - Files: `src/mentat/forecasting/vol_transition_service.py`
  - Tests: `tests/test_vol_forecast_service.py` — 8 tests: load model from bundle, predict returns valid probabilities, calibration returns metrics, status reports correctly, reload works, 503 when no model, feature count validation, stale detection
  - Pass/Fail: Pending

- [ ] **Task 3:** Add 4 API endpoints to `app.py`
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_vol_forecast_api.py` — 6 tests: POST predict happy path, GET calibration, GET status, POST reload, 503 no model, 400 bad features
  - Pass/Fail: Pending

- [ ] **Task 4:** Update API_CONTRACT.md with new endpoints
  - Files: `docs/API_CONTRACT.md`
  - Tests: N/A (documentation)
  - Pass/Fail: Pending

---

## Test summary

- New tests: 14 (8 service + 6 API)
- Total suite target: 663+ tests
- Regressions: 0

---

## Definition of Done

- [ ] dataset contract changes: N/A
- [ ] feature contract changes: N/A (uses existing vol_transition model feature contract)
- [ ] export + ingestion validation: VOL_TRANSITION bundle loaded via validate_bundle()
- [ ] parity test pass/fail: all 14 new tests pass; full suite with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/forecasting/__init__.py` | Module init |
| `src/mentat/forecasting/vol_transition_service.py` | Model serving + prediction + caching |
| `tests/test_vol_forecast_service.py` | Service unit tests |
| `tests/test_vol_forecast_api.py` | API endpoint tests |
