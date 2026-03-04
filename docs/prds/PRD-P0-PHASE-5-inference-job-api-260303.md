# PRD — Inference Job API (Crank Control M13 Unblock)

**Doc ID:** M-PRD-041
**Priority:** P0
**Phase scope:** Phase 5d
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (API), Crank Control (Strategy Inference UI)
**Last updated:** 2026-03-03

**Scope:** Expose the strategy inference pipeline as a job-oriented API so Crank Control can submit, list, inspect, and promote inference runs.

---

## Context

The strategy inference pipeline (`mentat.inference.bundle`, `mentat.inference.artifact`) is fully implemented and tested. Crank Control milestone M13 (Strategy Inference UI) is blocked because there is no HTTP API to drive it. This PRD adds the API surface.

---

## Endpoints

| Method | Path | Action |
|--------|------|--------|
| POST | `/api/inference/jobs` | Submit inference job (sync) |
| GET | `/api/inference/jobs` | List jobs (newest first, summary) |
| GET | `/api/inference/jobs/{id}` | Full job detail with bundle_path |
| POST | `/api/inference/jobs/{id}/promote` | Promote completed job to strategy artifact |

---

## Job Store

In-memory store with JSON persistence (mirrors backtest job pattern):
- `_INFERENCE_JOBS`, `_INFERENCE_JOB_ORDER`, `_MAX_INFERENCE_JOBS = 1000`
- Env: `MENTAT_INFERENCE_JOBS_PATH` → default `.mentat/inference_jobs.json`
- Persistence helpers: `_inference_jobs_path()`, `_persist_inference_jobs()`, `_load_inference_jobs()`, `_ensure_inference_jobs_loaded()`

---

## Request Model — `InferenceJobRequest`

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `trade_data_path` | `str` | required | Path to trade data CSV/JSON/Parquet |
| `name` | `str \| None` | `None` | Job name |
| `alpha` | `float` | `0.05` | Significance level |
| `run_rules` | `bool` | `True` | Run rule extraction |
| `run_validation` | `bool` | `True` | Run walk-forward validation |
| `n_folds` | `int` | `5` | CV folds |
| `max_depth` | `int` | `4` | Decision tree depth |
| `n_placebo_shuffles` | `int` | `100` | Placebo shuffles |
| `max_delay_steps` | `int` | `10` | Latency sensitivity steps |
| `random_state` | `int` | `42` | Random seed |
| `output_dir` | `str \| None` | `None` | Custom output dir |

---

## Key Functions Called

- `mentat.inference.bundle.build_strategy_inference_bundle` (submit)
- `mentat.inference.artifact.build_strategy_artifact_bundle` (promote)

---

## Discovery

`GET /api` includes `"inference_jobs": "/api/inference/jobs"` in links.

---

## Cross-repo

- **Crank Control:** M13 Strategy Inference UI can now call these endpoints.

---

## Acceptance Criteria

- 16 tests passing (`tests/test_inference_api.py`)
- Submit → list → get → promote lifecycle works end-to-end
- Job persistence survives process restart
- Discovery link present
