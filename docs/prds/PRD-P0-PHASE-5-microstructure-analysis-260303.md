# PRD — Market Microstructure Analysis (M12 Completion)

**Doc ID:** M-PRD-043
**Priority:** P0
**Phase scope:** Phase 5d (completing Phase 5c M12)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (API, research), Crank Control (Microstructure UI)
**Last updated:** 2026-03-03

**Scope:** Formalize the microstructure analysis module with a PRD and complete the missing API endpoints (slippage calibration, rolling Kyle's lambda).

---

## Context

The microstructure module (`mentat.microstructure`) was implemented in Phase 5c M12 with 3 endpoints (kyle-lambda, liquidity-score, slippage-predict) and 14 tests. Two endpoints were missing and no PRD existed. This PRD documents the module and adds the remaining endpoints.

---

## Module Components

| Component | File | Description |
|-----------|------|-------------|
| Kyle's Lambda | `src/mentat/microstructure/kyle_lambda.py` | Price impact estimation (single + rolling window) |
| Slippage Model | `src/mentat/microstructure/slippage.py` | OLS slippage calibration + prediction |
| Liquidity Score | `src/mentat/microstructure/liquidity.py` | Composite liquidity scoring (0-100) |

---

## API Endpoints (complete set)

| Method | Path | Status |
|--------|------|--------|
| POST | `/api/microstructure/kyle-lambda` | Phase 5c (existing) |
| POST | `/api/microstructure/liquidity-score` | Phase 5c (existing) |
| POST | `/api/microstructure/slippage-predict` | Phase 5c (existing) |
| POST | `/api/microstructure/slippage-calibrate` | **New** |
| POST | `/api/microstructure/rolling-kyle-lambda` | **New** |

---

## New Endpoints

### POST /api/microstructure/slippage-calibrate

**Request:** `SlippageCalibrateRequest`
- `order_sizes`, `spreads_bps`, `depths`, `volatilities`, `actual_slippage_bps` (all `list[float]`, min_length=20)

**Response:** `{coefficients, r_squared, mae_bps, n_observations, feature_names}`

**Errors:** 400 on ValueError or length mismatch, 422 if <20 observations.

### POST /api/microstructure/rolling-kyle-lambda

**Request:** `RollingKyleLambdaRequest`
- `prices`, `volumes` (`list[float]`, min_length=2), `sides` (optional), `window`, `min_observations`

**Response:** `list[{index, lambda_estimate, r_squared, n_observations}]`

**Errors:** 400 on length mismatch or input > 10,000 points.

---

## Cross-repo

- **Crank Control:** M12 docs milestone complete. Microstructure UI has full API surface.
- **Crank:** Can consume slippage calibration results for position sizing.

---

## Acceptance Criteria

- 20 tests passing (`tests/test_microstructure.py`): 14 existing + 6 new
- All 5 microstructure endpoints operational
- PRD documenting the module
