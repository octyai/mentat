# PRDM1 — Microstructure Analysis: Missing Endpoints + PRD

**PRD:** `PRD-P0-PHASE-5-microstructure-analysis-260303.md`
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM1 adds 2 missing API endpoints (slippage calibration, rolling Kyle's lambda) and 6 new tests to complete M12.

---

## Tasks

- [x] T1: `POST /api/microstructure/slippage-calibrate` — accept 5 arrays (min 20 elements), call `calibrate_slippage_model`, return coefficients/R²/MAE
- [x] T2: `POST /api/microstructure/rolling-kyle-lambda` — accept prices/volumes/sides, call `rolling_kyle_lambda`, return windowed estimates
- [x] T3: Input validation — length mismatch (400), insufficient data (422), input cap 10,000 points (400)
- [x] T4: 6 new tests (slippage_calibrate_api, slippage_calibrate_insufficient, slippage_calibrate_length_mismatch, rolling_kyle_lambda_api, rolling_kyle_lambda_bad_input, rolling_kyle_lambda_too_large)

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: 20 tests total (14 existing + 6 new), all pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/api/app.py` | SlippageCalibrateRequest, RollingKyleLambdaRequest, 2 new endpoints |
| `tests/test_microstructure.py` | 6 new tests appended (20 total) |
