# PRDS — Phase 5c/5d Repo Rollup (Mentat)

**Last updated:** 2026-03-03

---

## Links

### PRDs
- [PRD-P1-PHASE-5-volatility-regime-forecasting-api-260303.md](PRD-P1-PHASE-5-volatility-regime-forecasting-api-260303.md) — M-PRD-040 — Vol regime forecasting production API
- [PRD-P0-PHASE-5-inference-job-api-260303.md](PRD-P0-PHASE-5-inference-job-api-260303.md) — M-PRD-041 — Inference job API (unblocks M13)
- [PRD-P0-PHASE-5-ruin-analysis-api-260303.md](PRD-P0-PHASE-5-ruin-analysis-api-260303.md) — M-PRD-042 — Ruin analysis API + artifact files (unblocks M15)
- [PRD-P0-PHASE-5-microstructure-analysis-260303.md](PRD-P0-PHASE-5-microstructure-analysis-260303.md) — M-PRD-043 — Microstructure PRD + missing endpoints (completes M12)

### Milestones
- [PRDM1-P1-PHASE-5-volatility-regime-forecasting-api-260303.md](PRDM1-P1-PHASE-5-volatility-regime-forecasting-api-260303.md) — Service + endpoints + tests
- [PRDM1-P0-PHASE-5-inference-job-api-260303.md](PRDM1-P0-PHASE-5-inference-job-api-260303.md) — Job store + 4 endpoints + 16 tests
- [PRDM1-P0-PHASE-5-ruin-analysis-api-260303.md](PRDM1-P0-PHASE-5-ruin-analysis-api-260303.md) — Job store + 4 endpoints + 16 tests
- [PRDM1-P0-PHASE-5-microstructure-analysis-260303.md](PRDM1-P0-PHASE-5-microstructure-analysis-260303.md) — 2 endpoints + 6 tests

---

## Milestones + status

| Milestone | Tasks | Tests | Status |
|-----------|-------|-------|--------|
| PRDM1 — Vol Forecast Service | 4 tasks | 14 tests | In Progress |
| PRDM1 — Inference Job API (M-PRD-041) | 7 tasks | 16 tests | Complete |
| PRDM1 — Ruin Analysis API (M-PRD-042) | 7 tasks | 16 tests | Complete |
| PRDM1 — Microstructure Completion (M-PRD-043) | 4 tasks | 6 tests | Complete |

---

## Completed tasks summary

### M10 — Volatility Regime Forecasting API
- [x] `src/mentat/forecasting/__init__.py` — module init
- [x] `src/mentat/forecasting/vol_transition_service.py` — VolTransitionService (load, predict, calibrate, status)
- [x] 4 API endpoints in `src/mentat/api/app.py`: predict, calibration, status, reload
- [x] `tests/test_vol_forecast_service.py` — 8 tests (all pass)
- [x] `tests/test_vol_forecast_api.py` — 6 tests (all pass)

### M12 — Market Microstructure Analysis (PRD: M-PRD-043)
- [x] `src/mentat/microstructure/__init__.py` — module init
- [x] `src/mentat/microstructure/kyle_lambda.py` — Kyle's lambda estimation + rolling
- [x] `src/mentat/microstructure/slippage.py` — slippage model calibration + prediction
- [x] `src/mentat/microstructure/liquidity.py` — depth profile + liquidity scoring
- [x] 5 API endpoints: kyle-lambda, liquidity-score, slippage-predict, slippage-calibrate, rolling-kyle-lambda
- [x] `tests/test_microstructure.py` — 20 tests (all pass)

### M13 unblock — Inference Job API (M-PRD-041)
- [x] In-memory job store with JSON persistence
- [x] 4 API endpoints: submit, list, get, promote
- [x] Discovery link in `GET /api`
- [x] `tests/test_inference_api.py` — 16 tests (all pass)

### M15 unblock — Ruin Analysis API (M-PRD-042)
- [x] In-memory job store with JSON persistence
- [x] 3 ruin endpoints: analyze, list, get
- [x] Generic artifact file serving endpoint
- [x] `tests/test_ruin_api.py` — 16 tests (all pass)

### M11 — API Documentation
- [x] `docs/API_CONTRACT.md` — document all undocumented endpoints (in progress)

---

## Test summary

- New tests in Phase 5c: 28 (14 vol forecast + 14 microstructure)
- New tests in Phase 5d: 38 (16 inference + 16 ruin + 6 microstructure)
- Total suite: ~717 tests
- Regressions: 0

---

## Remaining tasks / blockers

- M11: API_CONTRACT.md documentation update (in progress)
- M10 PRDM1 Task 4: API_CONTRACT.md vol forecast endpoint docs

---

## Dependency graph

```
Phase 5c (Mentat Research)
  M10 Vol Forecasting API ──→ complete (service + endpoints + tests)
  M11 API Documentation ──→ in progress
  M12 Microstructure ──→ complete (module + 5 endpoints + 20 tests + PRD)
                           └──→ slippage calibration benefits from Phase 5a M3 execution data

Phase 5d (Crank-Control Blocker Removal)
  M-PRD-041 Inference Job API ──→ complete (unblocks M13 Strategy Inference UI)
  M-PRD-042 Ruin Analysis API ──→ complete (unblocks M15 Ruin UI)
  M-PRD-043 Microstructure PRD ──→ complete (completes M12 docs)
```

---

## Cross-repo work items

- `[repo: crank]` Create PRD for vol forecasting consumption: `PRD-P1-PHASE-5-volatility-forecasting-consumption-260303.md`
- `[repo: crank-control]` Forecast cards and probability timeline on Regimes page (Phase 5b M7)
- `[repo: crank]` Consume microstructure liquidity scores for position sizing adjustment
- `[repo: crank-control]` M13 Strategy Inference UI — now unblocked by inference job API
- `[repo: crank-control]` M15 Ruin UI — now unblocked by ruin analysis API + artifact file serving
