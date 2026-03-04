# Mentat HTTP API contract (Crank Control)

This document describes the HTTP API exposed by `mentat serve` for consumption by **Crank Control** (TCI). Base URL is configurable; default is `http://0.0.0.0:8000` (set `MENTAT_HOST` / `MENTAT_PORT` or use `mentat serve --host / --port`).

---

## Crank Control setup

Set **`NEXT_PUBLIC_MENTAT_API_URL`** in Crank Control's `.env` to the Mentat server base URL (e.g. `http://localhost:8000`).

- **Backtest API:** That URL connects to the Mentat Backtest API. Until set, run backtests via the Mentat or Crank CLI. When configured, the Backtest Lab page will list jobs, support parameter search, run new backtests, and show results (Sharpe/Sortino, equity curve, Monte Carlo).
- **Mentat ML service:** The same URL connects to the Mentat ML API (model registry, upload ONNX + feature config, drift). When configured, the ML page will show the registry, upload flow, and drift graph.

**ML API base path:** Crank Control can use a single base path **`/api/ml`** for ML operations. All of the following are implemented and equivalent to the `/api/models` variants:

| Operation | Path | Equivalent |
|-----------|------|------------|
| Health / version | `GET /api/ml/health` | `GET /api/health` |
| List models | `GET /api/ml/models` | `GET /api/models` |
| Get one model | `GET /api/ml/models/{id}` | `GET /api/models/{name}` |
| Upload bundle | `POST /api/ml/models` | `POST /api/models/upload` |
| Feature contract | `GET /api/ml/models/{id}/contract` | `GET /api/models/{name}/contract` |
| Feature stats (baseline) | `GET /api/ml/models/{id}/feature_stats` | `GET /api/models/{name}/feature_stats` |
| Drift comparison | `POST /api/ml/models/{id}/drift` | `POST /api/models/{name}/drift` |
| Run backtest | `POST /api/ml/backtest` | `POST /api/backtest` |
| Delete model | `DELETE /api/ml/models/{id}` | `DELETE /api/models/{name}` |

---

## Crank Control integration checklist

1. **Start Mentat API:** `mentat serve` (or `uvicorn mentat.api:app`). Default: `http://0.0.0.0:8000`.
2. **In Crank Control `.env`:** Set `NEXT_PUBLIC_MENTAT_API_URL=http://localhost:8000` (or your Mentat base URL).
3. **Optional server env:** See `examples/mentat-serve.env` for `MENTAT_MODELS_DIR`, `MENTAT_CORS_ORIGINS`, `MENTAT_BASE_DIR`, `MENTAT_HOST`, `MENTAT_PORT`.
4. **ML page:** Use base path `/api/ml` — list (`GET /api/ml/models`), get one (`GET /api/ml/models/:id`), upload (`POST /api/ml/models` with ZIP), feature contract (`GET /api/ml/models/:id/contract`), drift (`GET /api/ml/models/:id/feature_stats`, `POST /api/ml/models/:id/drift`), delete (`DELETE /api/ml/models/:id`).
5. **Backtest Lab:** Run backtest via `POST /api/backtest` or `POST /api/ml/backtest` (same body: `data_path`, `onnx_path`, `feature_config_path`, `include_equity_curve`). Paths are server-local.
6. **Discovery:** `GET /openapi.json`, `GET /docs` for schema and Swagger UI.

---

## Quick reference (all endpoints)

| Method | Path | Purpose |
|--------|------|--------|
| GET | `/api` | Discovery (service, version, links) |
| GET | `/api/ml` | ML discovery (service, version, links under `/api/ml`) |
| GET | `/api/health` | Health and version; models_dir and models_dir_accessible |
| GET | `/api/ml/health` | Alias for `/api/health` |
| GET | `/api/metrics` | Uptime, request counts, latency |
| GET | `/api/models` | List models (optional `limit`, `offset`; header `X-Total-Count`) |
| GET | `/api/ml/models` | Alias for list models |
| GET | `/api/models/{name}` | Single model metadata |
| GET | `/api/ml/models/{id}` | Alias for single model |
| POST | `/api/models/upload` | Upload ZIP bundle |
| POST | `/api/ml/models` | Alias for upload |
| DELETE | `/api/models/{name}` | Delete model and artifacts |
| DELETE | `/api/ml/models/{id}` | Alias for delete |
| GET | `/api/models/{name}/contract` | Feature contract |
| GET | `/api/ml/models/{id}/contract` | Alias for contract |
| GET | `/api/models/compare` | Compare models (ROC/AUC, optional ROC curves) |
| GET | `/api/ml/models/compare` | Alias for model comparison |
| GET | `/api/models/{name}/feature_stats` | Baseline feature stats (drift) |
| GET | `/api/ml/models/{id}/feature_stats` | Alias for feature_stats |
| POST | `/api/models/{name}/drift` | Compare current stats to baseline |
| POST | `/api/ml/models/{id}/drift` | Alias for drift |
| POST | `/api/backtest` | Run backtest (server-local paths) |
| POST | `/api/ml/backtest` | Alias for backtest |
| GET | `/api/backtest/jobs` | List recent backtest jobs (newest first) |
| POST | `/api/backtest/jobs` | Submit/run a backtest job (sync), returns job record |
| GET | `/api/backtest/jobs/{id}` | Backtest job detail (request/result/error) |
| GET | `/api/backtest/jobs/compare` | Compare backtest runs (leaderboard + metrics) |
| GET | `/api/ml/backtest/jobs` | Alias for backtest jobs list |
| POST | `/api/ml/backtest/jobs` | Alias for backtest jobs submit |
| GET | `/api/ml/backtest/jobs/{id}` | Alias for backtest job detail |
| GET | `/api/ml/backtest/jobs/compare` | Alias for backtest comparison |
| GET | `/api/backtest/parameter-search/jobs` | List parameter-search jobs |
| POST | `/api/backtest/parameter-search/jobs` | Submit parameter-search job (grid/random) |
| GET | `/api/backtest/parameter-search/jobs/{id}` | Parameter-search job detail |
| GET | `/api/ml/backtest/parameter-search/jobs` | Alias for parameter-search jobs list |
| POST | `/api/ml/backtest/parameter-search/jobs` | Alias for parameter-search jobs submit |
| GET | `/api/ml/backtest/parameter-search/jobs/{id}` | Alias for parameter-search job detail |
| POST | `/api/data/download-latest` | Download latest Binance historical data |
| GET | `/api/artifacts` | List artifact registry index |
| GET | `/api/ml/artifacts` | Alias for artifacts |
| POST | `/api/polymarket/analyze` | Run Polymarket edge analysis |
| GET | `/api/polymarket/leaders` | List analyzed leaders |
| GET | `/api/polymarket/leaders/{address}/diagnostics` | Leader diagnostics |
| GET | `/api/polymarket/leaders/{address}/factors` | Leader quality factors |
| GET | `/api/polymarket/leaders/{address}/quality` | Leader quality metrics |
| GET | `/api/polymarket/leaders/{address}/config` | Leader config recommendation |
| GET | `/api/polymarket/leaders/{address}/report` | Leader analysis report |
| POST | `/api/polymarket/portfolio/optimize` | Optimize leader portfolio allocation |
| GET | `/api/polymarket/portfolio/current` | Get current optimized portfolio |
| GET | `/api/polymarket/monitors` | List monitored leaders |
| POST | `/api/polymarket/monitors/{address}/configure` | Configure monitor thresholds |
| GET | `/api/polymarket/alerts` | List monitor alerts |
| POST | `/api/polymarket/monitors/{address}/check` | Trigger monitor check |
| GET | `/api/strategies` | List strategies (optional status filter) |
| GET | `/api/strategies/{strategy_id}` | Get strategy detail |
| POST | `/api/strategies/{strategy_id}/activate` | Update strategy status |
| POST | `/api/strategies/{strategy_id}/validate` | Validate strategy |
| POST | `/api/strategies/{strategy_id}/ab-role` | Set strategy A/B role |
| GET | `/api/strategies/ab-roles` | List strategies by A/B role |
| GET | `/api/venues` | List venue adapters |
| POST | `/api/ab-tests` | Run model A/B test |
| GET | `/api/ab-tests` | List A/B tests |
| GET | `/api/ab-tests/{test_id}` | Get A/B test result |
| DELETE | `/api/ab-tests/{test_id}` | Delete A/B test |
| POST | `/api/kalshi/bundle` | Build Kalshi edge bundle |
| POST | `/api/execution/trades` | Ingest trade execution |
| PATCH | `/api/execution/trades/{trade_id}/settle` | Settle trade |
| GET | `/api/execution/metrics/{model_id}` | Get execution metrics |
| GET | `/api/execution/timeline/{model_id}` | Get execution timeline |
| GET | `/api/execution/comparison/{model_id}` | Compare live vs backtest |
| POST | `/api/execution/check-drift/{model_id}` | Check execution drift |
| GET | `/api/retraining/requests` | List retraining requests |
| POST | `/api/retraining/requests/{request_id}/approve` | Approve retraining |
| POST | `/api/retraining/requests/{request_id}/reject` | Reject retraining |
| POST | `/api/forecasting/vol-transition/predict` | Predict regime transition |
| GET | `/api/forecasting/vol-transition/calibration` | Get vol model calibration |
| GET | `/api/forecasting/vol-transition/status` | Get vol model status |
| POST | `/api/forecasting/vol-transition/reload` | Reload vol model |
| POST | `/api/microstructure/kyle-lambda` | Estimate Kyle's lambda |
| POST | `/api/microstructure/liquidity-score` | Compute liquidity score |
| POST | `/api/microstructure/slippage-predict` | Predict trade slippage |
| POST | `/api/microstructure/slippage-calibrate` | Calibrate slippage model from observed data |
| POST | `/api/microstructure/rolling-kyle-lambda` | Rolling Kyle's lambda estimation |
| POST | `/api/inference/jobs` | Submit strategy inference job |
| GET | `/api/inference/jobs` | List inference jobs (newest first) |
| GET | `/api/inference/jobs/{id}` | Get inference job detail |
| POST | `/api/inference/jobs/{id}/promote` | Promote inference job to strategy artifact |
| POST | `/api/ruin/analyze` | Submit ruin analysis job |
| GET | `/api/ruin/jobs` | List ruin analysis jobs (newest first) |
| GET | `/api/ruin/jobs/{id}` | Get ruin analysis job detail |
| GET | `/api/artifacts/{bundle}/files/{file}` | Serve JSON artifact file from bundle |
| GET | `/api/auth/me` | Current principal (user_id, roles, permissions); wire-ready for Settings |
| GET | `/api/ml/auth/me` | Alias for auth/me |
| GET | `/api/roles` | List role definitions (id, name, description) for Settings |
| GET | `/api/ml/roles` | Alias for roles |

---

## Endpoints

### GET /api

**Purpose:** Discovery at the API base: service name, version, and links to health, docs, and OpenAPI. Useful when hitting the server base URL.

**Response:** `200 OK`, JSON:

```json
{
  "service": "Mentat API",
  "version": "0.1.0",
  "links": {
    "health": "/api/health",
    "auth": "/api/auth/me",
    "roles": "/api/roles",
    "model_compare": "/api/models/compare",
    "parameter_search_jobs": "/api/backtest/parameter-search/jobs",
    "docs": "/docs",
    "openapi": "/openapi.json"
  }
}
```

---

### GET /api/ml

**Purpose:** Discovery at the ML base path. Returns service name, version, and links to ML endpoints (health, models, backtest, docs, openapi). Use when Crank Control uses base path `/api/ml`.

**Response:** `200 OK`, JSON:

```json
{
  "service": "Mentat ML API",
  "version": "0.1.0",
  "links": {
    "health": "/api/ml/health",
    "models": "/api/ml/models",
    "backtest": "/api/ml/backtest",
    "model_compare": "/api/ml/models/compare",
    "parameter_search_jobs": "/api/ml/backtest/parameter-search/jobs",
    "auth": "/api/ml/auth/me",
    "roles": "/api/ml/roles",
    "docs": "/docs",
    "openapi": "/openapi.json"
  }
}
```

---

### GET /api/health

**Purpose:** Connectivity and version check for Crank Control. Includes models-dir path and accessibility so UIs can show "Mentat connected, models dir OK" vs "models dir missing".

**Response:** `200 OK`, JSON body:

```json
{
  "status": "ok",
  "version": "0.1.0",
  "models_dir": "/abs/path/to/models",
  "models_dir_accessible": true
}
```

- `version`: Mentat package version (from package metadata or fallback).
- `models_dir`: Resolved path of the model registry (from `MENTAT_MODELS_DIR`).
- `models_dir_accessible`: `true` if the registry directory exists or its parent exists (so the dir can be created on first upload); `false` if the path is not usable.

---

### GET /api/metrics

**Purpose:** Observability: uptime, request counts by path and status, and latency percentiles (p50, p95). For gateways or monitoring dashboards.

**Response:** `200 OK`, JSON:

```json
{
  "uptime_seconds": 3600.5,
  "requests_total": 42,
  "requests_by_path": { "/api/health": 10, "/api/models": 5, "/api/backtest": 2 },
  "requests_by_status": { "200": 38, "400": 2, "404": 2 },
  "latency_seconds": { "p50": 0.002, "p95": 0.15 }
}
```

- `uptime_seconds`: Time since server start.
- `requests_total`: Total completed requests since start.
- `requests_by_path`: Count per path (as received).
- `requests_by_status`: Count per HTTP status code (keys are strings).
- `latency_seconds`: Present when at least one request has been served; p50/p95 of last N request durations (N capped in-process).

---

### GET /api/models

**Purpose:** List exported model bundles (ONNX + feature config + short doc) in the server's models directory.

**Query (optional):** `limit` (int ≥ 0), `offset` (int ≥ 0). When omitted, the full list is returned. When provided, the response is the slice `[offset, offset+limit)` and the response header **`X-Total-Count`** is set to the total number of models (so UIs can show "Page 1 of N" without a second request).

**Response:** `200 OK`, JSON array of objects:

```json
[
  {
    "name": "my_model",
    "onnx": "my_model.onnx",
    "feature_config": true,
    "short_doc": true,
    "feature_stats": true,
    "data_manifest": false,
    "manifest": true,
    "version": "1.0.0"
  }
]
```

- `name`: Base name of the bundle (stem of the ONNX file).
- `onnx`: ONNX filename.
- `feature_config`: `true` if `{name}_feature_config.json` exists.
- `short_doc`: `true` if `{name}_short_doc.md` exists.
- `feature_stats`: `true` if `{name}_feature_stats.json` exists (train-set stats for drift).
- `data_manifest`: `true` if `{name}_data_manifest.json` exists (data paths, timestamp range).
- `manifest`: `true` if `{name}_manifest.json` exists (version, created_at).
- `version`: Optional; present when `{name}_manifest.json` exists and contains a `version` field (set via pipeline `model_version` or `--model-version`).

Models directory is given by `MENTAT_MODELS_DIR` (default: `models`), resolved relative to server cwd.

---

### GET /api/models/{model_name}

**Purpose:** Return metadata for a single model (same shape as one element of GET /api/models). For Crank Control ML page when opening a model by name.

**Response:** `200 OK`, JSON object with `name`, `onnx`, `feature_config`, `short_doc`, `feature_stats`, `data_manifest`, `manifest`, and optional `version` (same fields as list entry).

**Errors:** `400` for invalid name (e.g. path segments). `404` when no `{model_name}.onnx` exists in the models directory.

---

### POST /api/models/upload

**Purpose:** Upload a model bundle (ZIP) to the registry. Used by Crank Control ML page to add models.

**Request:** `multipart/form-data` with one file field:

- `bundle`: A `.zip` file containing at top level exactly one `*.onnx`, plus `{stem}_feature_config.json` and `{stem}_short_doc.md` (same stem as the ONNX file). Optional artifacts (e.g. `_feature_stats.json`, `_manifest.json`) are copied if present.

**Validation:** The server checks that ONNX and feature config load and one inference run succeeds (same as `mentat validate-bundle`). If validation fails, responds with `400` and does not copy files.

**Response:** `200 OK`, JSON:

```json
{
  "name": "my_model",
  "status": "uploaded"
}
```

**Upload size limit:** Request body must not exceed `MENTAT_MAX_UPLOAD_BYTES` (default 50 MiB). Larger uploads receive `413 Payload Too Large` with a detail message. Set the env var to allow larger bundles (e.g. `52428800` for 50 MiB).

**Errors:** `400` with `{"detail": "..."}` for non-ZIP upload, invalid ZIP, missing required files, or validation failure. `413` when body size exceeds `MENTAT_MAX_UPLOAD_BYTES`.

---

### POST /api/ml/models

**Purpose:** Same as `POST /api/models/upload`: upload a model bundle (ZIP). Provided so Crank Control can call `POST /api/ml/models` without change.

**Request / Response / Errors:** Identical to `POST /api/models/upload` (multipart form field for the ZIP; response `{ "name", "status": "uploaded" }`).

---

### DELETE /api/models/{model_name}

**Purpose:** Remove a model and its artifacts from the registry. Used by Crank Control ML page to delete a model.

**Response:** `200 OK`, JSON: `{ "name": "<model_name>", "status": "deleted" }`. The server removes the ONNX file and all known artifact files for that model (feature_config, short_doc, feature_stats, data_manifest, manifest, feature_importance, cv_report, calibration_params) from the models directory.

**Errors:** `400` for invalid model name. `404` when no `{model_name}.onnx` exists.

---

### DELETE /api/ml/models/{model_id}

**Purpose:** Same as `DELETE /api/models/{name}`. Crank Control can use `DELETE /api/ml/models/:id`.

**Response / Errors:** Same as `DELETE /api/models/{model_name}`.

---

### GET /api/models/{model_name}/contract

**Purpose:** Per-model feature contract for the Feature contract table in Crank Control: feature name, type, expected range, normalization. Built from feature_config (required) and feature_stats (optional).

**Response:** `200 OK`, JSON:

```json
{
  "feature_names": ["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5"],
  "window_length": 1,
  "features": [
    { "name": "imbalance", "type": "float", "normalization": { "mean": 0, "std": 0.5 }, "expected_range": { "mean": 0, "std": 0.5, "q25": -0.2, "q75": 0.2 } },
    { "name": "spread_pct", "type": "float" }
  ],
  "normalization": { "imbalance": { "mean": 0, "std": 0.5 } }
}
```

- `features`: One entry per feature with `name`, `type` (always `"float"`), optional `normalization` (mean/std), optional `expected_range` (mean, std, q25, q50, q75 when feature_stats exists).
- `normalization`: Present when feature_config has normalization; same as in feature_config.

**Errors:** `400` for invalid model name. `404` when model or feature_config is missing.

---

### GET /api/ml/models/{model_id}/contract

**Purpose:** Alias for `GET /api/models/{model_name}/contract`. Crank Control can use `GET /api/ml/models/:id/contract` to load the feature contract for the table.

**Response / Errors:** Same as `GET /api/models/{model_name}/contract`.

---

### GET /api/models/{model_name}/feature_stats

**Purpose:** Return the stored train-set feature stats (baseline) for a model. Used by Crank Control ML page to display baseline and to compare with current/live stats for drift.

**Response:** `200 OK`, JSON object: per-feature stats (e.g. `{"mean", "std", "q25", "q50", "q75"}`). Same format as `{name}_feature_stats.json` written by the pipeline.

**Errors:** `404` when the model has no `{name}_feature_stats.json` (e.g. trained without feature_stats export).

---

### POST /api/models/{model_name}/drift

**Purpose:** Compare current feature stats to the stored train-set baseline; returns per-feature and overall drift score for the drift graph.

**Request body:** JSON:

```json
{
  "feature_stats": {
    "imbalance": { "mean": 0.1, "std": 0.5 },
    "spread_pct": { "mean": 0.02, "std": 0.01 }
  }
}
```

- `feature_stats`: Same shape as baseline (at least `mean` and `std` per feature). Typically computed from a recent window of live or replay data.

**Response:** `200 OK`, JSON:

```json
{
  "per_feature": {
    "imbalance": { "mean_diff": 0.05, "std_ratio": 1.1, "drift_score": 0.12 },
    "spread_pct": { "mean_diff": -0.01, "std_ratio": 0.95, "drift_score": 0.05 }
  },
  "overall_drift_score": 0.085,
  "features": ["imbalance", "spread_pct"]
}
```

- `mean_diff`: current mean − baseline mean.
- `std_ratio`: current std / baseline std (1.0 = no change).
- `drift_score`: per-feature drift magnitude (normalized mean shift + std change); higher = more drift.
- `overall_drift_score`: mean of per-feature drift scores.

**Errors:** `404` when the model has no stored feature_stats.

---

### POST /api/backtest

**Purpose:** Run a backtest from ONNX + feature config on server-local Parquet data. Used by Backtest Lab in Crank Control.

**Request body:** JSON:

```json
{
  "data_path": "path/to/snapshots.parquet",
  "onnx_path": "path/to/model.onnx",
  "feature_config_path": "path/to/model_feature_config.json",
  "include_equity_curve": false,
  "run_monte_carlo": false,
  "num_monte_carlo_runs": 100
}
```

- Paths are **server-local**. If `MENTAT_BASE_DIR` is set, paths are resolved relative to it and must not escape it.
- `include_equity_curve`: If `true`, response includes `equity_curve` and `trade_pnls` (arrays of floats).
- `run_monte_carlo`: If `true`, response includes optional `monte_carlo` (wire-ready for Crank Control Backtest Lab).
- `num_monte_carlo_runs`: Number of bootstrap runs when `run_monte_carlo` is true (capped at 10000; default 100).

**Response:** `200 OK`, JSON object (matches Crank `BacktestResult` plus optional fields):

```json
{
  "total_pnl": 0.0,
  "total_fees": 0.0,
  "net_pnl": 0.0,
  "max_drawdown": 0.0,
  "num_trades": 0,
  "win_rate": 0.0,
  "sharpe_ratio": 0.0,
  "sortino_ratio": 0.0,
  "final_equity": 100000.0,
  "equity_curve": [100000.0, ...],
  "trade_pnls": [...],
  "monte_carlo": {
    "num_runs": 100,
    "pnl_percentiles": { "p5": -100.0, "p50": 50.0, "p95": 200.0 },
    "sharpe_percentiles": { "p5": -0.5, "p50": 0.3, "p95": 1.2 },
    "confidence_interval_95": [-80.0, 180.0]
  }
}
```

- `equity_curve` and `trade_pnls` are omitted when `include_equity_curve` is `false`.
- `monte_carlo` is present only when `run_monte_carlo` is `true`. It has: `num_runs`, `pnl_percentiles` (p5, p50, p95), `sharpe_percentiles` (p5, p50, p95), `confidence_interval_95` (2-element [lower, upper] for net PnL). When missing or empty, Crank Control can show the existing "future" placeholder.

**Errors:** `400` with `{"detail": "..."}` for missing files, invalid paths, or backtest failures.

---

### Backtest jobs (wire-ready list/table)

**Purpose:** Provide a simple jobs API for Backtest Lab job table and future parameter-search runners.
Jobs are persisted to disk in JSON (`MENTAT_BACKTEST_JOBS_PATH`, default `./.mentat/backtest_jobs.json`) so they survive Mentat restarts.

### GET /api/backtest/jobs

Returns latest jobs (newest first):

```json
{
  "jobs": [
    {
      "id": "uuid",
      "status": "completed",
      "created_at": "2026-02-21T20:10:00Z",
      "sharpe": 0.42,
      "sortino": 0.67,
      "start_date": "2025-01-01",
      "end_date": "2025-01-31",
      "symbol": "BTCUSDT"
    }
  ]
}
```

### POST /api/backtest/jobs

Request body: same as `POST /api/backtest` (plus optional `symbol`, `start_date`, `end_date` metadata).

Response: full job record:

```json
{
  "id": "uuid",
  "status": "completed",
  "created_at": "2026-02-21T20:10:00Z",
  "symbol": "BTCUSDT",
  "start_date": "2025-01-01",
  "end_date": "2025-01-31",
  "request": { "...": "..." },
  "result": { "net_pnl": 123.4, "sharpe_ratio": 0.42 },
  "error": null,
  "sharpe": 0.42,
  "sortino": 0.67
}
```

- Execution is currently synchronous: returns `status=completed` on success.
- On failure, endpoint returns `400` and records a failed job with `error`.

### GET /api/backtest/jobs/{id}

Returns full job record (same shape as POST response) or `404` if missing.

### GET /api/backtest/jobs/compare

Compares runs by key metrics:

```json
{
  "best_job_id": "uuid",
  "leaderboard": [
    { "id": "uuid", "metric": "sharpe_ratio", "value": 1.42 }
  ],
  "jobs": [
    {
      "id": "uuid",
      "status": "completed",
      "created_at": "2026-02-21T20:10:00Z",
      "net_pnl": 233.1,
      "sharpe_ratio": 1.42,
      "sortino_ratio": 2.11,
      "num_trades": 67,
      "max_drawdown": 54.0
    }
  ]
}
```

Query params:
- `job_ids` (optional comma-separated ids); when omitted, compares latest `limit` jobs.
- `limit` (default `5`, max `50`).
- `include_equity` (optional): include curves when present in stored result.

`/api/ml/backtest/jobs*` endpoints are aliases with identical behavior.

---

### Parameter search jobs (grid/random tuning)

**Purpose:** Hyperparameter search API for Backtest Lab parameter-search workflows.
Jobs are persisted to disk in JSON (`MENTAT_PARAMETER_SEARCH_JOBS_PATH`, default `./.mentat/parameter_search_jobs.json`).

### GET /api/backtest/parameter-search/jobs

Returns latest jobs (newest first):

```json
{
  "jobs": [
    {
      "id": "uuid",
      "status": "completed",
      "created_at": "2026-02-21T20:20:00Z",
      "method": "grid",
      "metric": "sharpe_ratio",
      "num_trials": 8,
      "num_succeeded": 8,
      "best_sharpe": 1.42,
      "best_net_pnl": 233.1
    }
  ]
}
```

### POST /api/backtest/parameter-search/jobs

Request body:

```json
{
  "data_path": "data/snapshots.parquet",
  "search_space": { "C": [0.1, 1.0, 10.0], "buy_threshold": [0.0, 0.1] },
  "method": "grid",
  "metric": "sharpe_ratio",
  "pipeline_overrides": { "train_ratio": 0.6, "val_ratio": 0.2, "test_ratio": 0.2 }
}
```

- `method`: `grid` or `random`.
- `metric`: `sharpe_ratio`, `net_pnl`, or `-max_drawdown`.
- `search_space` keys must be in `TUNEABLE_PARAMS` (`C`, `alpha`, `forward_n_steps`, `buy_threshold`, `sell_threshold`, `latency_snapshots`, `train_ratio`, `val_ratio`, `test_ratio`, `max_iter`).
- `pipeline_overrides`: optional base `PipelineConfig` overrides.

Response: full job record with `result.best_metrics` and `result.trials`.

### GET /api/backtest/parameter-search/jobs/{id}

Returns full job record (request/result/error) or `404` if missing.

`/api/ml/backtest/parameter-search/jobs*` endpoints are aliases.

---

### GET /api/models/compare

**Purpose:** Compare model artifacts by ROC/AUC when ROC reports are available.

Query params:
- `model_ids`: optional comma-separated model ids; defaults to all models.
- `include_curves`: optional boolean; when true includes `roc_curve`.

Response:

```json
{
  "metric": "roc_auc",
  "best_model_id": "model_b",
  "ranked_model_ids": ["model_b", "model_a"],
  "models": [
    { "id": "model_b", "roc_auc": 0.89 },
    { "id": "model_a", "roc_auc": 0.71 }
  ]
}
```

- Reads `{model}_roc_report.json` for `roc_auc` and optional `roc_curve`.
- Includes optional `version` (from `{model}_manifest.json`) and CV summary (from `{model}_cv_report.json`) when present.

`GET /api/ml/models/compare` is an alias.

---

### GET /api/auth/me (RBAC — Settings wire-ready)

**Purpose:** Current principal (user id, display name, roles, permissions). Crank Control Settings can call this to show "logged in as" and to gate UI by role. When no real auth is configured, Mentat uses env defaults so placeholders can be wired to real APIs.

**Optional request headers (for gateway or test overrides):**

- `X-User-Id`: User or service id (when not set, uses `MENTAT_RBAC_DEFAULT_USER`).
- `X-Roles`: Comma-separated role ids (when not set, uses `MENTAT_RBAC_DEFAULT_ROLES`).

**Response:** `200 OK`, JSON:

```json
{
  "user_id": "default",
  "display_name": "default",
  "roles": ["viewer"],
  "permissions": ["models:read", "backtest:read", "contract:read"]
}
```

- `roles`: Role ids for the current principal.
- `permissions`: Flattened list of scopes from those roles (e.g. `models:read`, `backtest:run`, `settings:write`). Settings can use this to show/hide sections.

**Environment (when no headers provided):** `MENTAT_RBAC_DEFAULT_USER` (default: `"default"`), `MENTAT_RBAC_DEFAULT_ROLES` (comma-separated; default: `"viewer"`). See `examples/mentat-serve.env`.

---

### GET /api/roles (RBAC — Settings wire-ready)

**Purpose:** List role definitions (id, name, description) for Settings role picker or assignment placeholders.

**Response:** `200 OK`, JSON:

```json
{
  "roles": [
    { "id": "viewer", "name": "Viewer", "description": "Read-only: models, backtest results, feature contract." },
    { "id": "operator", "name": "Operator", "description": "Run backtests, upload models; no delete or settings." },
    { "id": "admin", "name": "Admin", "description": "Full access: delete models, change settings." }
  ]
}
```

---

### GET /api/ml/auth/me and GET /api/ml/roles

**Purpose:** Aliases for `GET /api/auth/me` and `GET /api/roles` so Crank Control Settings can use base path `/api/ml`.

**Response / Errors:** Same as the non-ML paths.

---

## Data Management

### POST /api/data/download-latest

**Purpose:** Run the Binance historical download script to fetch latest data. Uses monthly Parquet for completed months and daily for the current month. Blocks until completion or timeout.

**Request body (optional):** JSON:

```json
{
  "config_path": "binance_download_config.toml",
  "force": false,
  "timeout_seconds": 600
}
```

- `config_path`: Path to the download config file (optional; defaults to `binance_download_config.toml`).
- `force`: When `true`, skip cache and re-download even if already present (default `false`).
- `timeout_seconds`: Max seconds to wait (60-3600; default 600).

**Response:** `200 OK`, JSON:

```json
{
  "status": "ok",
  "message": "Download completed",
  "stdout": "...",
  "stderr": ""
}
```

- `status`: `ok`, `failed`, or `timeout`.
- `message`: Summary message.
- `stdout` / `stderr`: Captured output from the download script.

**Errors:**
- `503` if download script not found; set `MENTAT_BASE_DIR` to repo root.
- `400` if config file not found.
- `500` on script execution failure.

---

## Artifact Registry

### GET /api/artifacts

**Purpose:** Return the artifact index from the server's artifacts directory (from `artifacts/index.json`). Used by Crank Control to discover available bundles and reports.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "bundle_type": "POLYMARKET_EDGE",
    "name": "leader_0x123...",
    "path": "artifacts/polymarket/0x123.../bundle.json",
    "created_at": "2026-02-21T10:00:00Z",
    "metadata_hash": "abc123def456"
  }
]
```

Each entry contains:
- `bundle_type`: Type of bundle (e.g. `POLYMARKET_EDGE`, `KALSHI_EDGE`, `VOL_TRANSITION`).
- `name`: Human-readable bundle name.
- `path`: Relative path to the bundle.
- `created_at`: ISO 8601 creation timestamp.
- `metadata_hash`: Hash of bundle metadata for change detection.

**Errors:** None (returns empty array if index missing).

---

### GET /api/ml/artifacts

**Purpose:** Alias for `GET /api/artifacts`. Allows Crank Control to use `/api/ml` base path uniformly.

**Response / Errors:** Same as `GET /api/artifacts`.

---

## Polymarket Analytics

### POST /api/polymarket/analyze

**Purpose:** Run comprehensive Polymarket edge analysis on trade data. Performs fair value calculation, edge estimation, leader classification, temporal arbitrage detection, and quality scoring.

**Request body:** JSON:

```json
{
  "trade_data_path": "data/trades.csv",
  "strike": null,
  "expiry_ts_ms": null,
  "fee_rate": 0.02,
  "settlement_rule": "above",
  "spot_prices_path": null,
  "leader_address": "0x1234...",
  "starting_equity": 100000
}
```

- `trade_data_path`: Path to trade data (CSV or Parquet).
- `strike`: Optional strike price for binary options.
- `expiry_ts_ms`: Optional expiration timestamp (milliseconds).
- `fee_rate`: Taker fee rate (default 0.02).
- `settlement_rule`: Settlement rule (`above` or `below`; default `above`).
- `spot_prices_path`: Optional path to spot price reference data.
- `leader_address`: Optional leader address for caching results.
- `starting_equity`: Starting capital for analysis (default 100000).

**Response:** `200 OK`, JSON with analysis artifacts:

```json
{
  "edge_summary": {
    "n_trades": 150,
    "mean_edge": 0.035,
    "std_edge": 0.025,
    "edge_percentiles": { "p25": 0.01, "p50": 0.03, "p75": 0.05 }
  },
  "leader_classification": {
    "primary_family": "scalper",
    "primary_confidence": 0.92,
    "secondary_family": "news_trader",
    "secondary_confidence": 0.08
  },
  "temporal_arb": {
    "decay_at_2": 0.45,
    "decay_at_5": 0.75,
    "classification": "moderate_decay"
  },
  "config_recommendation": {
    "position_multiplier": 1.2,
    "drift_tier": 0.03,
    "leverage": "1.5x"
  },
  "leader_quality": {
    "score": 82.5,
    "grade": "A",
    "recommendation": "copy_with_limits"
  },
  "report": "# Leader Analysis Report\n..."
}
```

**Errors:**
- `404` if trade data path not found.
- `500` on analysis failure (invalid data, processing error).

---

### GET /api/polymarket/leaders

**Purpose:** List all analyzed leaders sorted by quality score (descending).

**Response:** `200 OK`, JSON array:

```json
[
  {
    "address": "0x1234...",
    "score": 82.5,
    "grade": "A",
    "recommendation": "copy_with_limits",
    "primaryFamily": "scalper",
    "meanEdge": 0.035,
    "nTrades": 150,
    "analyzedAt": "2026-02-21T10:00:00Z"
  }
]
```

Leaders are sorted by `score` descending. Results come from the in-memory cache populated by `POST /api/polymarket/analyze` calls.

---

### GET /api/polymarket/leaders/{address}/diagnostics

**Purpose:** Return diagnostic metrics for a specific leader mapped to Crank Control's CopyLeaderDiagnostics contract.

**Response:** `200 OK`, JSON:

```json
{
  "address": "0x1234...",
  "temporalArbLikelihood": 0.45,
  "edgeSurvivalRate": 0.25,
  "driftExceedRate": 0.03,
  "medianDtMs": 2500,
  "confidence": 0.92,
  "generatedAt": "2026-02-21T10:00:00Z",
  "sampleSize": 150,
  "completeness": 1.0,
  "basis": "polymarket_edge_moderate_decay",
  "primaryFamily": "scalper",
  "recommendation": "copy_with_limits",
  "leaderGrade": "A",
  "leaderScore": 82.5,
  "meanEdge": 0.035,
  "favorablePct": 0.87,
  "winRate": 0.88
}
```

**Errors:** `404` if no analysis cached for this leader. Run `POST /api/polymarket/analyze` first with `leader_address` parameter.

---

### GET /api/polymarket/leaders/{address}/factors

**Purpose:** Return quality factors and contributions for a leader (strategy family components and quality breakdown).

**Response:** `200 OK`, JSON array of factors:

```json
[
  {
    "factor": "scalper_edge_consistency",
    "weight": 0.35,
    "contribution": 0.28
  },
  {
    "factor": "temporal_decay_resilience",
    "weight": 0.25,
    "contribution": 0.20
  },
  {
    "factor": "capital_efficiency",
    "weight": 0.20,
    "contribution": 0.18
  }
]
```

Each factor has:
- `factor`: Factor name.
- `weight`: Relative weight in quality calculation.
- `contribution`: Contribution to overall quality score.

**Errors:** `404` if no analysis cached for this leader.

---

### GET /api/polymarket/leaders/{address}/quality

**Purpose:** Return the leader quality metrics object from cached analysis.

**Response:** `200 OK`, JSON:

```json
{
  "score": 82.5,
  "grade": "A",
  "recommendation": "copy_with_limits",
  "win_rate": 0.88,
  "sharpe_ratio": 1.45,
  "max_drawdown": 0.15,
  "consistency_score": 0.91
}
```

**Errors:** `404` if no analysis cached for this leader.

---

### GET /api/polymarket/leaders/{address}/config

**Purpose:** Return the config recommendation from cached analysis (position size, leverage, risk tiers).

**Response:** `200 OK`, JSON:

```json
{
  "position_multiplier": 1.2,
  "drift_tier": 0.03,
  "leverage": "1.5x",
  "rebalance_frequency": "daily",
  "max_position_pct": 0.10,
  "stop_loss_pct": 0.20
}
```

**Errors:** `404` if no analysis cached for this leader.

---

### GET /api/polymarket/leaders/{address}/report

**Purpose:** Return the markdown analysis report for a leader.

**Response:** `200 OK`, JSON:

```json
{
  "report": "# Leader Analysis Report\n\n## Edge Summary\n...\n## Recommendations\n..."
}
```

**Errors:** `404` if no analysis cached for this leader.

---

### POST /api/polymarket/portfolio/optimize

**Purpose:** Optimize allocation across multiple leaders subject to correlation, quality, and budget constraints.

**Request body:** JSON:

```json
{
  "leader_addresses": ["0x1234...", "0x5678...", "0xabcd..."],
  "max_correlation": 0.7,
  "min_quality": 50.0,
  "max_family_pct": 0.5,
  "budget_usd": 100000,
  "min_leaders": 5,
  "min_trades_per_leader": 20
}
```

- `leader_addresses`: List of leader addresses to include (must all be analyzed).
- `max_correlation`: Maximum pairwise correlation between leaders (default 0.7).
- `min_quality`: Minimum quality score to include a leader (default 50.0).
- `max_family_pct`: Max allocation to any single strategy family (default 0.5).
- `budget_usd`: Total portfolio budget (default 100000).
- `min_leaders`: Minimum leaders for constrained optimization; below this uses equal-weight (default 5).
- `min_trades_per_leader`: Minimum trades to qualify (default 20).

**Response:** `200 OK`, JSON:

```json
{
  "weights": {
    "0x1234...": 0.25,
    "0x5678...": 0.30,
    "0xabcd...": 0.45
  },
  "method": "slsqp",
  "excluded_leaders": ["0xdead..."],
  "excluded_reasons": {
    "0xdead...": "quality_below_threshold"
  },
  "penalties": {
    "correlation_penalty": 0.02,
    "family_concentration_penalty": 0.05
  },
  "total_budget": 100000,
  "_optimized_at": "2026-02-21T10:00:00Z"
}
```

**Errors:** `404` if any requested leader not analyzed. Run `POST /api/polymarket/analyze` for all leaders first.

---

### GET /api/polymarket/portfolio/current

**Purpose:** Retrieve the most recently optimized portfolio allocation.

**Response:** `200 OK`, JSON (same structure as POST response):

```json
{
  "weights": { "0x1234...": 0.25, "0x5678...": 0.75 },
  "method": "slsqp",
  "total_budget": 100000,
  "_optimized_at": "2026-02-21T10:00:00Z"
}
```

**Errors:** `404` if no portfolio has been optimized yet. Call `POST /api/polymarket/portfolio/optimize` first.

---

## Polymarket Monitoring

### GET /api/polymarket/monitors

**Purpose:** List all monitored leaders with their current status and recent alerts.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "address": "0x1234...",
    "last_analyzed_at": "2026-02-21T10:00:00Z",
    "primary_family": "scalper",
    "recent_alerts": [
      { "type": "quality_drop", "severity": "medium", "triggered_at": "2026-02-21T09:30:00Z" }
    ],
    "config_overrides": {
      "quality_drop_threshold": 60
    }
  }
]
```

**Errors:** None (returns empty array if no monitors configured).

---

### POST /api/polymarket/monitors/{address}/configure

**Purpose:** Set per-leader monitor threshold overrides (thresholds are normally defaults from `MonitorConfig`).

**Request body (optional):** JSON:

```json
{
  "edge_decay_threshold": 0.5,
  "confidence_drop_threshold": 0.05,
  "quality_drop_threshold": 60.0,
  "max_inactive_hours": 24.0,
  "trigger_mode": "any"
}
```

All fields are optional; only provided values override defaults.

**Response:** `200 OK`, JSON:

```json
{
  "address": "0x1234...",
  "config": {
    "edge_decay_threshold": 0.5,
    "quality_drop_threshold": 60.0
  }
}
```

**Errors:** None.

---

### GET /api/polymarket/alerts

**Purpose:** List monitoring alerts, optionally filtered by leader address or time range.

**Query params:**
- `address` (optional): Filter by leader address.
- `since` (optional): ISO 8601 timestamp; return alerts since this time.
- `limit` (1-1000, default 100): Max alerts to return.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "type": "quality_drop",
    "severity": "medium",
    "triggered_at": "2026-02-21T09:30:00Z",
    "leader_address": "0x1234...",
    "message": "Quality score dropped from 85 to 65",
    "details": {
      "previous_score": 85,
      "current_score": 65,
      "threshold": 70
    }
  }
]
```

**Errors:** None (returns empty array if no alerts).

---

### POST /api/polymarket/monitors/{address}/check

**Purpose:** Manually trigger a monitor check for a specific leader.

**Request body:** None.

**Response:** `200 OK`, JSON array of triggered alerts:

```json
[
  {
    "type": "quality_drop",
    "severity": "high",
    "triggered_at": "2026-02-21T10:15:00Z",
    "leader_address": "0x1234...",
    "message": "Critical quality drop detected"
  }
]
```

Returns empty array if no alerts triggered.

**Errors:** None.

---

## Strategy Management

### GET /api/strategies

**Purpose:** List strategy artifacts in the artifacts directory, optionally filtered by status.

**Query params:**
- `status` (optional): Filter by status (`draft`, `validated`, `active`, `retired`).

**Response:** `200 OK`, JSON array:

```json
[
  {
    "id": "strategy_001",
    "name": "Momentum Strategy v1",
    "version": "1.0.0",
    "status": "active",
    "compatibility_version": "0.1.0",
    "bundle_type": "STRATEGY",
    "created_at": "2026-02-20T15:00:00Z"
  }
]
```

**Errors:** None (returns empty array if no strategies).

---

### GET /api/strategies/{strategy_id}

**Purpose:** Get full details for a single strategy including spec and metadata.

**Response:** `200 OK`, JSON:

```json
{
  "id": "strategy_001",
  "name": "Momentum Strategy v1",
  "version": "1.0.0",
  "status": "active",
  "compatibility_version": "0.1.0",
  "bundle_type": "STRATEGY",
  "created_at": "2026-02-20T15:00:00Z",
  "path": "/abs/path/to/strategy/bundle",
  "spec": {
    "name": "Momentum Strategy",
    "description": "...",
    "parameters": { "lookback": 20, "threshold": 0.02 }
  }
}
```

**Errors:** `404` if strategy not found.

---

### POST /api/strategies/{strategy_id}/activate

**Purpose:** Update strategy lifecycle status (draft → validated → active → retired).

**Request body:** JSON:

```json
{
  "status": "active"
}
```

- `status`: Target status (`validated`, `active`, or `retired`).

**Response:** `200 OK`, JSON:

```json
{
  "id": "strategy_001",
  "status": "active",
  "message": "Status updated to active"
}
```

**Errors:** `404` if strategy not found. `400` for invalid status transition.

---

### POST /api/strategies/{strategy_id}/validate

**Purpose:** Run dry-run validation on a strategy artifact (check config, load models, test inference).

**Request body:** None.

**Response:** `200 OK`, JSON with validation result:

```json
{
  "valid": true,
  "checks": {
    "config_loads": true,
    "models_loadable": true,
    "inference_test": true,
    "schema_valid": true
  },
  "messages": []
}
```

**Errors:** `404` if strategy not found. `500` if validation fails with exception.

---

### POST /api/strategies/{strategy_id}/ab-role

**Purpose:** Assign A/B testing role (champion/challenger/none) to a strategy for experimentation.

**Request body:** JSON:

```json
{
  "role": "champion"
}
```

- `role`: `champion`, `challenger`, or `none`.

**Response:** `200 OK`, JSON:

```json
{
  "id": "strategy_001",
  "ab_role": "champion",
  "message": "ab_role set to champion"
}
```

**Errors:** `400` for invalid role value.

---

### GET /api/strategies/ab-roles

**Purpose:** List strategies with A/B roles assigned, optionally filtered by role.

**Query params:**
- `role` (optional): Filter by role (`champion` or `challenger`). When omitted, returns all strategies with any A/B role set.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "id": "strategy_001",
    "name": "Momentum Strategy v1",
    "version": "1.0.0",
    "status": "active",
    "ab_role": "champion",
    "bundle_type": "STRATEGY",
    "created_at": "2026-02-20T15:00:00Z"
  }
]
```

**Errors:** None (returns empty array if no matching strategies).

---

## Venue Discovery

### GET /api/venues

**Purpose:** List all registered venue adapters (Kalshi, Polymarket, etc.) with their configuration.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "name": "kalshi",
    "display_name": "Kalshi",
    "description": "Binary options trading venue",
    "base_url": "https://trading-api.kalshi.com/trade-api/v2",
    "supports": ["market_data", "trading", "account_info"],
    "fee_schedule": {
      "taker_fee": 0.07,
      "maker_fee": 0.0,
      "settlement_fee": 0.0
    }
  },
  {
    "name": "polymarket",
    "display_name": "Polymarket",
    "description": "Prediction markets trading venue",
    "base_url": "https://clob.polymarket.com",
    "supports": ["market_data", "trading"],
    "fee_schedule": {
      "taker_fee": 0.02
    }
  }
]
```

**Errors:** None (returns empty array if no venues registered).

---

## A/B Testing

### POST /api/ab-tests

**Purpose:** Run a model A/B test comparing champion vs challenger on historical data with statistical validation.

**Request body:** JSON:

```json
{
  "champion_model_dir": "my_model_v1",
  "challenger_model_dir": "my_model_v2",
  "data_path": "data/backtest_data.parquet",
  "stat_method": "paired_ttest",
  "alpha": 0.05,
  "promotion_policy": "all",
  "metrics": ["net_pnl", "sharpe_ratio", "max_drawdown", "win_rate"]
}
```

- `champion_model_dir`: Bundle directory name (under `MENTAT_MODELS_DIR`).
- `challenger_model_dir`: Bundle directory name (under `MENTAT_MODELS_DIR`).
- `data_path`: Path to Parquet backtest data (server-local).
- `stat_method`: `paired_ttest` or `bootstrap_ci`.
- `alpha`: Significance level (0.001-0.5; default 0.05).
- `promotion_policy`: `all` (all metrics must pass) or `any` (any metric passes).
- `metrics`: List of metrics to compare.

**Response:** `200 OK`, JSON:

```json
{
  "test_id": "test-uuid",
  "created_at": "2026-02-21T10:00:00Z",
  "champion_model_dir": "my_model_v1",
  "challenger_model_dir": "my_model_v2",
  "stat_method": "paired_ttest",
  "alpha": 0.05,
  "promotion_policy": "all",
  "results": {
    "net_pnl": {
      "champion_mean": 500.0,
      "challenger_mean": 520.0,
      "p_value": 0.03,
      "significant": true,
      "winner": "challenger"
    },
    "sharpe_ratio": {
      "champion_mean": 1.2,
      "challenger_mean": 1.35,
      "p_value": 0.15,
      "significant": false
    }
  },
  "overall_winner": "challenger",
  "promote_challenger": true
}
```

**Errors:**
- `404` if champion or challenger model directory not found.
- `400` if feature configs missing or data file not found.
- `500` if ONNX loading or test execution fails.

---

### GET /api/ab-tests

**Purpose:** List all A/B test results (newest first).

**Query params:**
- `limit` (1-500, default 50): Max tests to return.
- `offset` (default 0): Skip first N tests.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "test_id": "test-uuid",
    "created_at": "2026-02-21T10:00:00Z",
    "champion_model_dir": "my_model_v1",
    "challenger_model_dir": "my_model_v2",
    "overall_winner": "challenger",
    "promote_challenger": true
  }
]
```

**Errors:** None (returns empty array if no tests).

---

### GET /api/ab-tests/{test_id}

**Purpose:** Get full result details for a specific A/B test.

**Response:** `200 OK`, JSON (full test record as in POST response).

**Errors:** `404` if test not found.

---

### DELETE /api/ab-tests/{test_id}

**Purpose:** Delete a stored A/B test result.

**Response:** `200 OK`, JSON:

```json
{
  "test_id": "test-uuid",
  "status": "deleted"
}
```

**Errors:** `404` if test not found.

---

## Kalshi Bundle

### POST /api/kalshi/bundle

**Purpose:** Build a Kalshi edge analysis bundle from trade data and market metadata.

**Request body:** JSON:

```json
{
  "market_meta": {
    "ticker": "AAPL-240322",
    "strike": 150.0,
    "expiry_ts_ms": 1711099200000
  },
  "trades_data": [
    {
      "timestamp_ms": 1709000000000,
      "price": 150.5,
      "size": 10,
      "side": "buy"
    }
  ],
  "output_dir": null
}
```

- `market_meta`: Market metadata dict (ticker, strike, expiration, etc.).
- `trades_data`: List of trade dicts with timestamp_ms, price, size, side.
- `output_dir`: Optional output directory; uses temp dir if omitted.

**Response:** `200 OK`, JSON with bundle artifacts:

```json
{
  "output_dir": "/tmp/mentat_kalshi_xyz/bundle",
  "edge_summary": {
    "n_trades": 150,
    "mean_edge": 0.025,
    "std_edge": 0.015
  },
  "bundle": {
    "bundle_type": "KALSHI_EDGE",
    "created_at": "2026-02-21T10:00:00Z",
    "artifacts": ["edge_summary.json", "report.md"]
  },
  "report": "# Kalshi Edge Analysis\n..."
}
```

**Errors:** `500` on bundle build failure (invalid data, processing error).

---

## Execution Feedback Loop

### POST /api/execution/trades

**Purpose:** Ingest a trade execution result from Crank for live-vs-backtest comparison and drift detection.

**Request body:** JSON:

```json
{
  "trade_id": "trade_123",
  "strategy_id": "strategy_001",
  "model_id": "my_model_v1",
  "venue": "kalshi",
  "side": "buy",
  "price": 150.5,
  "size": 10,
  "fee": 0.7,
  "timestamp_ms": 1709000000000,
  "market_id": "AAPL-240322",
  "slippage_bps": 2.5,
  "latency_ms": 50.0,
  "settled": false,
  "settlement_price": null,
  "realized_pnl": null,
  "model_predicted_score": 0.85,
  "signal_ts_ms": 1708999999900
}
```

All fields are persisted to ExecutionDB for performance tracking.

**Response:** `200 OK`, JSON:

```json
{
  "trade_id": "trade_123",
  "status": "ingested"
}
```

**Errors:** `500` on database insert failure.

---

### PATCH /api/execution/trades/{trade_id}/settle

**Purpose:** Settle a trade with final settlement price and realized PnL.

**Request body:** JSON:

```json
{
  "settlement_price": 151.2,
  "realized_pnl": 7.0
}
```

**Response:** `200 OK`, JSON:

```json
{
  "trade_id": "trade_123",
  "status": "settled",
  "realized_pnl": 7.0
}
```

**Errors:** `404` if trade not found.

---

### GET /api/execution/metrics/{model_id}

**Purpose:** Get aggregate live execution metrics for a model (total trades, win rate, PnL, etc.).

**Response:** `200 OK`, JSON:

```json
{
  "n_trades": 150,
  "n_settled": 145,
  "n_wins": 128,
  "win_rate": 0.88,
  "total_pnl": 5234.50,
  "avg_pnl_per_trade": 34.90,
  "avg_slippage_bps": 2.1,
  "sharpe_ratio": 1.45,
  "max_drawdown": 0.15,
  "latest_trade_at": "2026-02-21T10:00:00Z"
}
```

**Errors:** None (returns zero/empty metrics if no trades).

---

### GET /api/execution/timeline/{model_id}

**Purpose:** Get performance timeline snapshots (periodic P&L, win rate, Sharpe over time).

**Query params:**
- `limit` (1-500, default 50): Max snapshots to return.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "timestamp": "2026-02-21T10:00:00Z",
    "cumulative_pnl": 5234.50,
    "n_trades": 150,
    "win_rate": 0.88,
    "sharpe_ratio": 1.45,
    "max_drawdown": 0.15
  }
]
```

**Errors:** None (returns empty array if no snapshots).

---

### GET /api/execution/comparison/{model_id}

**Purpose:** Compare live execution performance against backtest predictions.

**Query params:**
- `backtest_net_pnl` (required): Backtest net PnL for comparison.
- `backtest_win_rate` (optional): Backtest win rate.

**Response:** `200 OK`, JSON:

```json
{
  "performance_ratio": 1.05,
  "degradation_severity": "low",
  "live_net_pnl": 5500.0,
  "backtest_net_pnl": 5234.50,
  "live_win_rate": 0.88,
  "backtest_win_rate": 0.85,
  "slippage_impact": 234.50,
  "latency_impact": 45.25
}
```

- `performance_ratio`: Live PnL / backtest PnL.
- `degradation_severity`: `low` (≤5%), `medium` (5-15%), `high` (>15%).

**Errors:** None.

---

### POST /api/execution/check-drift/{model_id}

**Purpose:** Run live performance and prediction accuracy drift checks. Creates a retraining request if critical drift detected.

**Request body (optional):** JSON:

```json
{
  "backtest_net_pnl": 5234.50,
  "strategy_id": "strategy_001"
}
```

- `backtest_net_pnl`: Reference backtest PnL for drift comparison.
- `strategy_id`: Associated strategy ID (for retraining context).

**Response:** `200 OK`, JSON:

```json
{
  "model_id": "my_model_v1",
  "alerts": [
    {
      "type": "win_rate_drift",
      "severity": "medium",
      "triggered_at": "2026-02-21T10:00:00Z",
      "message": "Win rate dropped from 85% to 72%"
    }
  ],
  "n_alerts": 1,
  "retraining_request": {
    "request_id": "req_uuid",
    "model_id": "my_model_v1",
    "strategy_id": "strategy_001",
    "status": "pending_approval",
    "alerts": [...],
    "created_at": "2026-02-21T10:00:00Z"
  }
}
```

If no critical drift, `retraining_request` is `null`.

**Errors:** None.

---

## Retraining

### GET /api/retraining/requests

**Purpose:** List retraining requests, optionally filtered by status and model.

**Query params:**
- `status` (optional): Filter by status (`pending_approval`, `approved`, `rejected`, `completed`, `failed`).
- `model_id` (optional): Filter by model ID.
- `limit` (1-500, default 50): Max requests to return.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "request_id": "req_uuid",
    "model_id": "my_model_v1",
    "strategy_id": "strategy_001",
    "status": "pending_approval",
    "alerts": [
      { "type": "win_rate_drift", "severity": "medium" }
    ],
    "created_at": "2026-02-21T10:00:00Z",
    "approved_at": null,
    "approved_by": null
  }
]
```

**Errors:** None (returns empty array if no requests).

---

### POST /api/retraining/requests/{request_id}/approve

**Purpose:** Approve a pending retraining request to trigger training pipeline.

**Request body (optional):** JSON:

```json
{
  "approved_by": "alice@example.com"
}
```

- `approved_by`: Human identifier for audit (default `"human"`).

**Response:** `200 OK`, JSON:

```json
{
  "request_id": "req_uuid",
  "model_id": "my_model_v1",
  "status": "approved",
  "approved_at": "2026-02-21T10:05:00Z",
  "approved_by": "alice@example.com"
}
```

**Errors:** `404` if request not found or not in `pending_approval` status.

---

### POST /api/retraining/requests/{request_id}/reject

**Purpose:** Reject a pending retraining request.

**Request body:** None.

**Response:** `200 OK`, JSON:

```json
{
  "request_id": "req_uuid",
  "model_id": "my_model_v1",
  "status": "rejected",
  "rejected_at": "2026-02-21T10:05:00Z"
}
```

**Errors:** `404` if request not found or not in `pending_approval` status.

---

## Volatility Forecasting

### POST /api/forecasting/vol-transition/predict

**Purpose:** Predict next-regime transition probabilities from current features and regime ID.

**Request body:** JSON:

```json
{
  "features": [0.5, -0.1, 0.8, 0.2, -0.3],
  "feature_names": ["momentum", "reversion", "volatility", "sentiment", "volume"],
  "current_regime": 1
}
```

- `features`: Current feature values (array of floats).
- `feature_names`: Optional feature names for validation.
- `current_regime`: Current regime ID (0, 1, 2, etc.).

**Response:** `200 OK`, JSON:

```json
{
  "predicted_regime": 2,
  "transition_probabilities": {
    "regime_0": 0.05,
    "regime_1": 0.10,
    "regime_2": 0.75,
    "regime_3": 0.10
  },
  "confidence": 0.92,
  "model_name": "vol_transition_v1",
  "model_estimator": "RandomForestClassifier",
  "cached": false
}
```

- `predicted_regime`: Most likely next regime.
- `transition_probabilities`: Probability for each regime.
- `confidence`: Confidence in prediction.
- `cached`: Whether result came from cache (same features within TTL).

**Errors:**
- `400` for wrong feature count or invalid data.
- `503` if no model loaded; build a VOL_TRANSITION bundle first.

---

### GET /api/forecasting/vol-transition/calibration

**Purpose:** Return calibration metrics for the loaded vol transition model.

**Response:** `200 OK`, JSON:

```json
{
  "accuracy": 0.82,
  "brier_score": 0.15,
  "ece": 0.08,
  "n_predictions": 5000,
  "model_name": "vol_transition_v1",
  "estimator": "RandomForestClassifier",
  "classes": [0, 1, 2, 3],
  "n_train": 50000
}
```

- `accuracy`: Classification accuracy on validation set.
- `brier_score`: Brier score (calibration measure).
- `ece`: Expected Calibration Error.
- `classes`: List of regime IDs in training set.

**Errors:** `503` if no model loaded.

---

### GET /api/forecasting/vol-transition/status

**Purpose:** Get vol transition model status (loaded, stale, missing).

**Response:** `200 OK`, JSON:

```json
{
  "status": "loaded",
  "model_name": "vol_transition_v1",
  "loaded_at": "2026-02-21T09:30:00Z",
  "bundle_path": "/path/to/artifacts/vol_transition_v1/bundle.json",
  "stale": false,
  "ttl_seconds": 3600
}
```

- `status`: `loaded`, `not_loaded`, or `stale`.
- `stale`: `true` if model older than TTL (use `/reload` to refresh).

**Errors:** None.

---

### POST /api/forecasting/vol-transition/reload

**Purpose:** Force reload the vol transition model from the latest bundle.

**Request body:** None.

**Response:** `200 OK`, JSON (same as GET status):

```json
{
  "status": "loaded",
  "model_name": "vol_transition_v1",
  "loaded_at": "2026-02-21T10:00:00Z"
}
```

**Errors:** `503` if no VOL_TRANSITION bundle found to reload.

---

## Market Microstructure

### POST /api/microstructure/kyle-lambda

**Purpose:** Estimate Kyle's lambda (price impact coefficient) from order flow data using regression.

**Request body:** JSON:

```json
{
  "prices": [150.0, 150.1, 150.05, 150.2, ...],
  "volumes": [100, 150, 80, 200, ...],
  "sides": [1, -1, -1, 1, ...],
  "min_observations": 30
}
```

- `prices`: Array of mid-prices or trade prices.
- `volumes`: Array of unsigned trade volumes.
- `sides`: Optional array of trade signs (+1 buy, -1 sell). Inferred via tick rule if omitted.
- `min_observations`: Minimum valid observations (default 30; must be ≥10).

**Response:** `200 OK`, JSON:

```json
{
  "lambda_estimate": 0.00025,
  "r_squared": 0.72,
  "t_statistic": 8.5,
  "n_observations": 500,
  "intercept": 0.001,
  "std_error": 0.00003
}
```

- `lambda_estimate`: Price impact per unit volume (coefficient).
- `r_squared`: Model fit (0-1).
- `t_statistic`: Statistical significance of lambda.
- `std_error`: Standard error of lambda estimate.

**Errors:** `400` for insufficient data (< min_observations) or invalid array lengths.

---

### POST /api/microstructure/liquidity-score

**Purpose:** Compute a composite liquidity score (0-100) from market microstructure conditions.

**Request body:** JSON:

```json
{
  "spread_bps": 5.0,
  "bid_depth_5": 50000,
  "ask_depth_5": 45000,
  "spread_benchmark_bps": 10.0,
  "depth_benchmark": 10000.0
}
```

- `spread_bps`: Current bid-ask spread in basis points.
- `bid_depth_5`: Total bid volume at top 5 levels.
- `ask_depth_5`: Total ask volume at top 5 levels.
- `spread_benchmark_bps`: Reference spread for comparison (default 10.0).
- `depth_benchmark`: Reference depth for comparison (default 10000.0).

**Response:** `200 OK`, JSON:

```json
{
  "score": 78,
  "grade": "B+",
  "spread_component": 85,
  "depth_component": 75,
  "imbalance_component": 70,
  "resilience_component": 78
}
```

- `score`: Overall liquidity score (0-100).
- `grade`: Letter grade (A+ to F).
- Each component (0-100): Contribution to overall score from different aspects.

**Errors:** None.

---

### POST /api/microstructure/slippage-predict

**Purpose:** Predict slippage for a trade using a calibrated regression model.

**Request body:** JSON:

```json
{
  "order_size": 1000,
  "spread_bps": 5.0,
  "depth": 50000,
  "volatility": 0.15,
  "model_coefficients": {
    "size": 0.0001,
    "spread": 0.5,
    "depth": -0.00001,
    "volatility": 0.02
  },
  "model_mae_bps": 5.0
}
```

- `order_size`: Size of the trade.
- `spread_bps`: Current bid-ask spread.
- `depth`: Current market depth.
- `volatility`: Current realized volatility.
- `model_coefficients`: Calibrated model coefficients (feature weights).
- `model_mae_bps`: Model mean absolute error (for confidence interval).

**Response:** `200 OK`, JSON:

```json
{
  "predicted_slippage_bps": 8.5,
  "confidence_interval": [3.5, 13.5],
  "risk_level": "medium"
}
```

- `predicted_slippage_bps`: Expected slippage in basis points.
- `confidence_interval`: 95% confidence interval [lower, upper].
- `risk_level`: `low` (<5bps), `medium` (5-15bps), `high` (>15bps).

**Errors:** None.

---

## Error responses

All error responses (4xx and 5xx) return a JSON body with at least a **`detail`** field (string or list). Crank Control can parse errors uniformly by reading `detail`. Example: `{ "detail": "Model not found: xyz" }`. Validation errors may return `detail` as a list of per-field messages. HTTP status reflects the error type (400 Bad Request, 404 Not Found, 413 Payload Too Large, 500 Internal Server Error, 503 Service Unavailable).

---

## CORS and environment

- **CORS:** Allowed origins are set via `MENTAT_CORS_ORIGINS` (comma-separated; default: `http://localhost:3000`). Credentials and usual methods/headers are allowed so the browser can call the API from Crank Control.
- **Base URL in Crank Control:** Set `NEXT_PUBLIC_MENTAT_API_URL` (e.g. `http://localhost:8000`) in Crank Control's `.env` so the UI targets the Mentat server.
- **OpenAPI:** When the server is running, `GET /openapi.json` returns the OpenAPI 3 schema; `GET /docs` serves Swagger UI for interactive discovery.
- **RBAC (Settings):** Optional env for default principal when no auth headers are present: `MENTAT_RBAC_DEFAULT_USER` (default: `"default"`), `MENTAT_RBAC_DEFAULT_ROLES` (comma-separated; default: `"viewer"`). Settings placeholders can call `GET /api/auth/me` and `GET /api/roles` (or `/api/ml` variants) and wire to real APIs; later swap for API key or JWT without changing the response contract.

No change to the existing Crank–Mentat **data** contracts (Parquet schema, feature vector, ONNX I/O) is implied by this API.

---

## Venue adapters — environment variables

### Kalshi

| Variable | Default | Description |
|----------|---------|-------------|
| `MENTAT_KALSHI_API_KEY` | `""` | Bearer token for Kalshi REST API authentication. Required to call live endpoints (`get_trades`, `get_market`). When absent the client operates without auth (public endpoints only). |
| `MENTAT_KALSHI_BASE_URL` | `https://trading-api.kalshi.com/trade-api/v2` | Override the Kalshi REST API base URL. Useful for demo/sandbox environments (e.g. `https://demo-api.kalshi.co/trade-api/v2`). |

**Usage:** Set these in your shell environment or in `examples/mentat-serve.env` before starting `mentat serve`.

```bash
export MENTAT_KALSHI_API_KEY="your-kalshi-api-key"
export MENTAT_KALSHI_BASE_URL="https://trading-api.kalshi.com/trade-api/v2"
```

**Rate limiting:** The Kalshi client enforces a default of 60 requests per minute (`rate_limit_rpm=60`) with a minimum inter-request interval of 1 second. This is configurable via `VenueConfig.rate_limit_rpm` when constructing `KalshiAdapter` programmatically.

**Fee structure:** Kalshi charges a flat taker fee of $0.07 per contract (`KALSHI_TAKER_FEE = 0.07`) with no settlement fee. The `FeeSchedule.effective_fee()` returns `0.07` for use in edge and PnL calculations.

### Polymarket

| Variable | Default | Description |
|----------|---------|-------------|
| `MENTAT_POLYMARKET_API_KEY` | `""` | API key for Polymarket CLOB authentication (when required). |

---

## Phase 5d — Inference Job API (M-PRD-041)

### POST /api/inference/jobs

**Purpose:** Submit a strategy inference job. Runs `build_strategy_inference_bundle()` synchronously.

**Request body:** JSON
```json
{
  "trade_data_path": "path/to/trades.csv",
  "name": "optional_name",
  "alpha": 0.05,
  "run_rules": true,
  "run_validation": true,
  "n_folds": 5,
  "max_depth": 4,
  "n_placebo_shuffles": 100,
  "max_delay_steps": 10,
  "random_state": 42,
  "output_dir": null
}
```

**Response:** `200 OK` — job record with `id`, `status`, `bundle_path`, `n_trades`, `win_rate`, `n_significant`, `account_stats`, `hypothesis_results`.

**Errors:** `400` if trade data file not found.

### GET /api/inference/jobs

**Purpose:** List inference jobs (newest first, summary fields only).

**Response:** `200 OK` — array of `{id, status, name, created_at, n_trades, win_rate, n_significant}`.

### GET /api/inference/jobs/{id}

**Purpose:** Get full detail for an inference job, including bundle_path and full account_stats/hypothesis_results.

**Response:** `200 OK` — full job record.

**Errors:** `404` if job not found.

### POST /api/inference/jobs/{id}/promote

**Purpose:** Promote a completed inference job to a strategy artifact bundle.

**Response:** `200 OK` — `{job_id, artifact_path, status: "promoted"}`.

**Errors:** `400` if job not completed; `404` if job not found; `500` if promotion fails.

**Env:** `MENTAT_INFERENCE_JOBS_PATH` — path for persisted inference jobs JSON (default: `.mentat/inference_jobs.json`).

---

## Phase 5d — Ruin Analysis API (M-PRD-042)

### POST /api/ruin/analyze

**Purpose:** Submit a ruin analysis. Runs `build_ruin_bundle()` synchronously.

**Request body:** JSON
```json
{
  "trade_pnls": [100.0, -50.0, 200.0, ...],
  "name": "optional_name",
  "starting_equity": 100000.0,
  "n_runs": 1000,
  "block_length": 5,
  "ruin_threshold": 0.5,
  "fractions": null,
  "scenarios": null,
  "seed": 42,
  "output_dir": null
}
```

**Response:** `200 OK` — job record with `id`, `status`, `bundle_path`, `n_trades`, `moderate_fraction`, `ruin_curve`.

**Errors:** `422` if `trade_pnls` has fewer than 2 elements.

### GET /api/ruin/jobs

**Purpose:** List ruin analysis jobs (newest first, summary fields).

**Response:** `200 OK` — array of `{id, status, name, created_at, n_trades, moderate_fraction}`.

### GET /api/ruin/jobs/{id}

**Purpose:** Get full detail for a ruin analysis job.

**Response:** `200 OK` — full job record with `ruin_curve`.

**Errors:** `404` if job not found.

**Env:** `MENTAT_RUIN_JOBS_PATH` — path for persisted ruin jobs JSON (default: `.mentat/ruin_jobs.json`).

---

## Phase 5d — Artifact File Serving

### GET /api/artifacts/{bundle_name}/files/{filename}

**Purpose:** Serve a JSON file from an artifact bundle directory.

**Security:** Rejects path traversal (`..`, `/`, `\` in path components). Only serves `.json` files.

**Response:** `200 OK` — parsed JSON content.

**Errors:** `400` for invalid path or non-JSON file; `404` if bundle or file not found.

---

## Phase 5d — Microstructure Completion (M-PRD-043)

### POST /api/microstructure/slippage-calibrate

**Purpose:** Calibrate a slippage model from observed trade data.

**Request body:** JSON — 5 arrays of equal length (min 20): `order_sizes`, `spreads_bps`, `depths`, `volatilities`, `actual_slippage_bps`.

**Response:** `200 OK` — `{coefficients, r_squared, mae_bps, n_observations, feature_names}`.

**Errors:** `400` if array lengths mismatch or ValueError; `422` if arrays have fewer than 20 elements.

### POST /api/microstructure/rolling-kyle-lambda

**Purpose:** Compute Kyle's lambda over a rolling window.

**Request body:** JSON — `prices`, `volumes` (min 2 elements), optional `sides`, `window` (default 100), `min_observations` (default 30).

**Response:** `200 OK` — array of `{index, lambda_estimate, r_squared, n_observations}`.

**Errors:** `400` if lengths mismatch, input exceeds 10,000 points, or ValueError.
