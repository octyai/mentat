# PRD — Ruin Analysis API + Artifact File Serving (Crank Control M15 Unblock)

**Doc ID:** M-PRD-042
**Priority:** P0
**Phase scope:** Phase 5d
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (API), Crank Control (Ruin UI)
**Last updated:** 2026-03-03

**Scope:** Expose the ruin simulation pipeline as a job API and add generic artifact file serving for Crank Control bundle browsers.

---

## Context

The ruin simulation bundle (`mentat.backtest.ruin.build_ruin_bundle`) is implemented and tested. Crank Control milestone M15 (Ruin UI) is blocked because there is no HTTP API. This PRD adds the API surface plus a generic artifact file endpoint.

---

## Endpoints

| Method | Path | Action |
|--------|------|--------|
| POST | `/api/ruin/analyze` | Submit ruin analysis (sync) |
| GET | `/api/ruin/jobs` | List jobs (newest first, summary) |
| GET | `/api/ruin/jobs/{id}` | Full job detail with ruin_curve |
| GET | `/api/artifacts/{bundle_name}/files/{filename}` | Serve JSON from any bundle dir |

---

## Job Store

In-memory store with JSON persistence:
- `_RUIN_JOBS`, `_RUIN_JOB_ORDER`, `_MAX_RUIN_JOBS = 500`
- Env: `MENTAT_RUIN_JOBS_PATH` → default `.mentat/ruin_jobs.json`

---

## Request Model — `RuinAnalyzeRequest`

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `trade_pnls` | `list[float]` | required (min 2) | Per-trade PnLs |
| `name` | `str \| None` | `None` | Job name |
| `starting_equity` | `float` | `100,000` | Starting equity |
| `n_runs` | `int` | `1000` | Monte Carlo runs |
| `block_length` | `int` | `5` | Bootstrap block length |
| `ruin_threshold` | `float` | `0.5` | Ruin threshold fraction |
| `fractions` | `list[float] \| None` | `None` | Custom fractions |
| `scenarios` | `list[dict] \| None` | `None` | Stress scenarios |
| `seed` | `int` | `42` | Random seed |
| `output_dir` | `str \| None` | `None` | Custom output dir |

---

## Artifact File Serving Security

- Reject path traversal (`..`, `/`, `\` in path components)
- Only serve `.json` files
- Resolve via `_artifacts_dir() / bundle_name / filename`

---

## Key Function Called

- `mentat.backtest.ruin.build_ruin_bundle`

---

## Discovery

`GET /api` includes `"ruin_analyze": "/api/ruin/analyze"` in links.

---

## Cross-repo

- **Crank Control:** M15 Ruin UI can now call these endpoints and browse artifact files.

---

## Acceptance Criteria

- 16 tests passing (`tests/test_ruin_api.py`)
- Submit → list → get lifecycle works end-to-end
- Artifact file serving with security validation
- Job persistence survives process restart
