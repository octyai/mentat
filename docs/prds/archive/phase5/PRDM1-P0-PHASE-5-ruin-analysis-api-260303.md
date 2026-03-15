# PRDM1 — Ruin Analysis API: Job Store, Endpoints, Artifact Files, Tests

**PRD:** `PRD-P0-PHASE-5-ruin-analysis-api-260303.md`
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM1 covers ruin job store + 3 ruin endpoints + generic artifact file serving + 16 tests.

---

## Tasks

- [x] T1: In-memory ruin job store (`_RUIN_JOBS`, `_RUIN_JOB_ORDER`) with JSON persistence via `MENTAT_RUIN_JOBS_PATH`
- [x] T2: `POST /api/ruin/analyze` — call `build_ruin_bundle`, persist job with ruin_curve, trade_stats, sizing_bands
- [x] T3: `GET /api/ruin/jobs` — list jobs newest-first with summary (id, status, name, n_trades, moderate_fraction)
- [x] T4: `GET /api/ruin/jobs/{id}` — full job detail with ruin_curve
- [x] T5: `GET /api/artifacts/{bundle_name}/files/{filename}` — generic artifact file serving with path traversal protection and `.json`-only constraint
- [x] T6: Discovery link `ruin_analyze` in `GET /api` response
- [x] T7: 16 tests covering submit (success, fields, bad_pnls, scenarios, fractions), list (empty, after_submit, newest_first), get (exists, 404), persistence, artifact_file (served, 404_bundle, 404_file, traversal_400, non_json_400)

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (API surface only)
- [x] export + ingestion validation: Job store persistence + artifact file serving validated
- [x] parity test pass/fail: 16 tests, all pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/api/app.py` | Ruin job store, RuinAnalyzeRequest, 3 ruin endpoints + generic artifact file endpoint |
| `tests/test_ruin_api.py` | 16 tests |
