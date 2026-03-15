# PRDM1 — Inference Job API: Job Store, Endpoints, Tests

**PRD:** `PRD-P0-PHASE-5-inference-job-api-260303.md`
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM1 covers the full implementation: in-memory job store with persistence, 4 API endpoints, discovery link, and 16 tests.

---

## Tasks

- [x] T1: In-memory job store (`_INFERENCE_JOBS`, `_INFERENCE_JOB_ORDER`) with JSON persistence via `MENTAT_INFERENCE_JOBS_PATH`
- [x] T2: `POST /api/inference/jobs` — validate trade data path, call `build_strategy_inference_bundle`, persist job with account_stats and hypothesis_results
- [x] T3: `GET /api/inference/jobs` — list jobs newest-first with summary fields (id, status, name, n_trades, win_rate, n_significant)
- [x] T4: `GET /api/inference/jobs/{id}` — full job detail with bundle_path
- [x] T5: `POST /api/inference/jobs/{id}/promote` — call `build_strategy_artifact_bundle` with original params, return artifact_path
- [x] T6: Discovery link `inference_jobs` in `GET /api` response
- [x] T7: 16 tests covering submit (success, bad_path, fields, name, overrides), list (empty, after_submit, newest_first), get (exists, 404), promote (success, not_completed, unknown, creates_artifact), persistence, discovery

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (API surface only)
- [x] export + ingestion validation: Job store persistence validated
- [x] parity test pass/fail: 16 tests, all pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/api/app.py` | Job store globals, persistence helpers, InferenceJobRequest model, 4 endpoints |
| `tests/test_inference_api.py` | 16 tests |
