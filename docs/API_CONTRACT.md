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
| POST | `/api/retraining/requests` | Create retraining request |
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
| GET | `/api/retention/policies` | List data retention policies |
| PUT | `/api/retention/policies/{policy_name}` | Update retention policy TTL/enabled |
| POST | `/api/retention/purge` | Trigger manual retention purge |
| GET | `/api/retention/history` | Retention purge history |
| GET | `/api/scheduler/status` | Scheduler status and job list |
| POST | `/api/scheduler/start` | Start background scheduler |
| POST | `/api/scheduler/stop` | Stop background scheduler |
| POST | `/api/scheduler/jobs/{job_id}/trigger` | Manually trigger a scheduled job |
| PUT | `/api/scheduler/jobs/{job_id}` | Configure scheduled job interval/enabled |
| POST | `/api/snapshots/aggregate/{model_id}` | Aggregate performance snapshot |
| GET | `/api/snapshots/summary/{model_id}` | Get latest snapshot summary |
| GET | `/api/snapshots/timeline/{model_id}` | Get snapshot timeline |
| GET | `/api/snapshots/history` | Get aggregation history |
| POST | `/api/promotion/evaluate` | Evaluate champion vs challenger promotion |
| POST | `/api/promotion/rollback/{decision_id}` | Rollback a promotion decision |
| GET | `/api/promotion/history` | Get promotion decision history |
| GET | `/api/promotion/decisions/{decision_id}` | Get a specific promotion decision |
| POST | `/api/strategy-drift/check` | Run strategy drift detection |
| POST | `/api/kelly/sizing` | Kelly criterion position sizing |
| POST | `/api/kelly/ruin` | Kelly sizing with ruin probability |
| POST | `/api/tail-risk/analyze` | Comprehensive tail risk analysis |
| POST | `/api/tail-risk/cvar` | Historical and parametric CVaR |
| POST | `/api/tail-risk/stress-test` | Stress test scenarios |
| POST | `/api/exec-algos/compare` | Compare TWAP/VWAP/optimal-split |
| POST | `/api/exec-algos/simulate` | Simulate specific execution algorithm |
| POST | `/api/exec-algos/optimal-split` | Compute optimal order splitting |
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
| GET | `/api/events/stream` | SSE event stream (real-time) |
| GET | `/api/events/history` | Recent events from ring buffer |
| GET | `/api/events/types` | List all event types |
| GET | `/api/governance/audit-log` | Query governance audit log |
| GET | `/api/governance/lineage/{model_id}` | Model lineage chain |
| GET | `/api/governance/lineage/{model_id}/graph` | Model lineage DAG |
| GET | `/api/governance/model-cards` | List model cards |
| GET | `/api/governance/model-cards/{model_id}` | Get model card |
| POST | `/api/governance/model-cards/{model_id}` | Create/update model card |
| GET | `/api/governance/promotion-decisions` | List promotion decisions |
| GET | `/api/governance/promotion-decisions/{decision_id}` | Get promotion decision |
| GET | `/api/migrations/status` | Get migration status for all databases |
| GET | `/api/alerting/rules` | List all alert rules |
| POST | `/api/alerting/rules` | Add or update an alert rule |
| DELETE | `/api/alerting/rules/{rule_id}` | Delete an alert rule |
| POST | `/api/alerting/test` | Test alert dispatch by publishing a test event |
| GET | `/api/alerting/stats` | Get alerting pipeline statistics |
| GET | `/api/dragonfly/subscriber/status` | Get Dragonfly subscriber stats and running state |
| GET | `/api/dragonfly/state` | Get current CrankStateCache snapshot |
| POST | `/api/backtest/regime-sizing` | Analyze regime-aware position sizing |
| GET | `/api/features/registry` | List registered features |
| POST | `/api/features/registry` | Register a new feature |
| GET | `/api/features/registry/{name}` | Get a feature definition by name |
| POST | `/api/features/registry/seed` | Seed default features from FEATURE_NAMES |
| GET | `/api/features/sets` | List feature sets |
| POST | `/api/features/sets` | Create a feature set |
| POST | `/api/features/values` | Store feature values |
| GET | `/api/features/values` | Query feature values (point-in-time or range) |
| POST | `/api/backtest/walk-forward` | Run walk-forward optimization |
| POST | `/api/backtest/portfolio` | Run portfolio-level backtest across multiple strategies |
| POST | `/api/features/ingest` | Ingest a market snapshot and compute features |
| GET | `/api/features/engine/status` | Get streaming feature engine status |
| GET | `/api/features/latest/{entity_id}` | Get latest features for an entity |
| GET | `/api/features/historical` | Get historical features (point-in-time or range) |
| GET | `/api/features/serving/metrics` | Get feature serving performance metrics |
| GET | `/api/execution/attribution/{trade_id}` | Get PnL attribution for a settled trade |
| GET | `/api/execution/attribution/leader/{address}` | Aggregated PnL attribution for a leader |
| GET | `/api/execution/attribution/portfolio` | Portfolio-level PnL attribution |
| GET | `/api/polymarket/leaders/{address}/reputation` | Get leader reputation score |
| GET | `/api/polymarket/leaders/reputation` | List all leader reputations |
| POST | `/api/polymarket/leaders/{address}/reputation/update` | Force reputation update |
| POST | `/api/portfolio/cross-venue/optimize` | Optimize cross-venue portfolio allocation |
| GET | `/api/portfolio/cross-venue/current` | Get current cross-venue allocation |
| GET | `/api/discovery/status` | Get discovery pipeline status |
| GET | `/api/discovery/candidates` | List discovered leader candidates |
| POST | `/api/discovery/scan` | Trigger manual discovery scan |
| GET | `/api/rebalancing/status` | Get rebalancing reactor status |
| GET | `/api/rebalancing/history` | Get rebalance decision history |
| POST | `/api/rebalancing/configure` | Update reactor configuration |
| POST | `/api/rebalancing/start` | Start reactor background thread |
| POST | `/api/rebalancing/stop` | Stop reactor background thread |
| POST | `/api/backtest/copy-trading` | Run copy-trading portfolio backtest |
| GET | `/api/portfolio/history` | Historical portfolio snapshots |
| GET | `/api/portfolio/performance` | Aggregated portfolio performance metrics |
| GET | `/api/research/analyses` | List registered research analyses |
| POST | `/api/research/analyses/{name}/run` | Run a research analysis by name |
| GET | `/api/research/indexers` | List registered research indexers |
| POST | `/api/research/indexers/{name}/run` | Run a research indexer by name |
| GET | `/api/research/calibration/{venue}` | Get calibration curve for a venue |
| GET | `/api/research/features` | List research-derived feature specs |
| POST | `/api/research/features/register` | Register research features in feature store |
| GET | `/api/research/fee-accuracy` | On-chain fee estimation accuracy metrics |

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

### POST /api/retraining/requests

**Purpose:** Create a retraining request (pending human approval). Intended for external callers (e.g. Crank) to request retraining when local drift is detected.

**Request body:** JSON:

```json
{
  "model_id": "my_model_v1",
  "strategy_id": "strategy_001",
  "reason": "performance_degradation",
  "priority": "high",
  "details": {
    "drift_score": 0.85,
    "source": "crank_local_drift"
  }
}
```

- `model_id` (required): Model ID to retrain.
- `strategy_id` (optional, default `""`): Associated strategy ID.
- `reason` (optional, default `"manual"`): One of `performance_degradation`, `prediction_drift`, `consecutive_losses`, `manual`.
- `priority` (optional, default `"normal"`): One of `low`, `normal`, `high`, `critical`.
- `details` (optional): Arbitrary JSON object with additional context.

**Response:** `201 OK`, JSON:

```json
{
  "request_id": "req_uuid",
  "model_id": "my_model_v1",
  "strategy_id": "strategy_001",
  "reason": "performance_degradation",
  "status": "pending_approval",
  "priority": "high",
  "created_at": "2026-03-04T10:00:00Z",
  "approved_at": null,
  "approved_by": null,
  "completed_at": null,
  "details": {
    "drift_score": 0.85,
    "source": "crank_local_drift"
  }
}
```

---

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

## Phase 6 — Data Retention (M-PRD-046)

### GET /api/retention/policies

**Purpose:** List all data retention policies with current TTL and enabled status.

**Response:** `200 OK`, JSON:

```json
{
  "policies": [
    {
      "name": "jobs",
      "ttl_days": 90,
      "enabled": true,
      "description": "Job store records"
    },
    {
      "name": "executions",
      "ttl_days": 180,
      "enabled": true,
      "description": "Execution results"
    }
  ]
}
```

---

### PUT /api/retention/policies/{policy_name}

**Purpose:** Update a retention policy's TTL or enabled status.

**Query params:**
- `ttl_days` (optional, ≥1): New TTL in days.
- `enabled` (optional, boolean): Enable or disable policy.

**Response:** `200 OK`, JSON with updated policy.

**Errors:** `404` if policy not found.

---

### POST /api/retention/purge

**Purpose:** Manually trigger retention purge across all data stores.

**Response:** `200 OK`, JSON:

```json
{
  "results": [
    { "policy": "executions", "records_purged": 42 },
    { "policy": "alerts", "records_purged": 15 }
  ],
  "total_purged": 57
}
```

---

### GET /api/retention/history

**Purpose:** Get recent retention purge history.

**Query params:**
- `limit` (1-500, default 50): Max results.

**Response:** `200 OK`, JSON with `history` array.

---

## Phase 6 — Background Scheduler (M-PRD-048)

### GET /api/scheduler/status

**Purpose:** Get scheduler running status and all job statuses.

**Response:** `200 OK`, JSON:

```json
{
  "running": true,
  "jobs": [
    {
      "job_id": "leader_check",
      "enabled": true,
      "interval_seconds": 300,
      "last_run_at": "2026-03-04T10:00:00Z",
      "next_run_at": "2026-03-04T10:05:00Z",
      "run_count": 42,
      "error_count": 0
    }
  ]
}
```

---

### POST /api/scheduler/start

**Purpose:** Start the background scheduler.

**Response:** `200 OK`, JSON (same as status).

---

### POST /api/scheduler/stop

**Purpose:** Stop the background scheduler.

**Response:** `200 OK`, JSON (same as status).

---

### POST /api/scheduler/jobs/{job_id}/trigger

**Purpose:** Manually trigger a scheduled job to run immediately.

**Response:** `200 OK`, JSON with job run result.

**Errors:** `404` if job not found.

---

### PUT /api/scheduler/jobs/{job_id}

**Purpose:** Configure a scheduled job's interval or enabled status.

**Query params:**
- `interval_seconds` (optional, ≥10): New interval in seconds.
- `enabled` (optional, boolean): Enable or disable job.

**Response:** `200 OK`, JSON with updated job config.

**Errors:** `404` if job not found.

---

## Phase 6 — Snapshot Aggregation (M-PRD-051)

### POST /api/snapshots/aggregate/{model_id}

**Purpose:** Trigger performance snapshot aggregation for a model.

**Query params:**
- `strategy_id` (optional): Strategy ID to scope aggregation.

**Response:** `200 OK`, JSON with aggregated snapshot including rolling stats (7d/30d/90d), trend analysis, and severity classification.

---

### GET /api/snapshots/summary/{model_id}

**Purpose:** Get the latest aggregation summary for a model.

**Response:** `200 OK`, JSON with latest snapshot summary and rolling stats.

**Errors:** `404` if no snapshots for model.

---

### GET /api/snapshots/timeline/{model_id}

**Purpose:** Get performance snapshot timeline (historical snapshots).

**Query params:**
- `limit` (1-500, default 50): Max snapshots.

**Response:** `200 OK`, JSON:

```json
{
  "model_id": "my_model_v1",
  "snapshots": [...],
  "count": 42
}
```

---

### GET /api/snapshots/history

**Purpose:** Get recent snapshot aggregation history.

**Query params:**
- `limit` (1-500, default 50): Max results.

**Response:** `200 OK`, JSON with `history` array.

---

## Phase 6 — Model Promotion Pipeline (M-PRD-050)

### POST /api/promotion/evaluate

**Purpose:** Evaluate whether to promote a challenger model over a champion based on A/B test results.

**Request body:** JSON:

```json
{
  "champion_id": "model_v1",
  "challenger_id": "model_v2",
  "ab_test_result": {
    "recommendation": "prefer_b",
    "p_value": 0.02,
    "effect_size": 0.15
  }
}
```

- `champion_id`: Current champion model/strategy ID.
- `challenger_id`: Challenger model/strategy ID.
- `ab_test_result`: A/B test result dict with `recommendation` key (`prefer_a`, `prefer_b`, `no_difference`).

**Response:** `200 OK`, JSON:

```json
{
  "decision_id": "uuid",
  "champion_id": "model_v1",
  "challenger_id": "model_v2",
  "action": "promote",
  "reason": "Challenger significantly outperforms champion",
  "created_at": "2026-03-04T10:00:00Z"
}
```

- `action`: `promote`, `keep`, `inconclusive`, or `error`.

**Env:** `MENTAT_AUTO_PROMOTE` — set to `true` to auto-promote (default: `false`, requires manual confirmation).

---

### POST /api/promotion/rollback/{decision_id}

**Purpose:** Rollback a promotion decision.

**Response:** `200 OK`, JSON with rolled-back decision details.

**Errors:** `404` if decision not found.

---

### GET /api/promotion/history

**Purpose:** Get promotion decision history.

**Query params:**
- `limit` (1-500, default 50): Max results.

**Response:** `200 OK`, JSON with `history` array.

---

### GET /api/promotion/decisions/{decision_id}

**Purpose:** Get a specific promotion decision.

**Response:** `200 OK`, JSON with full decision details.

**Errors:** `404` if decision not found.

---

## Phase 6 — Strategy Drift Detection (M-PRD-054)

### POST /api/strategy-drift/check

**Purpose:** Run strategy drift detection on provided return/signal data. Detects Sharpe decay (CUSUM), signal aging (IC decay), and regime mismatch.

**Request body:** JSON:

```json
{
  "returns": [0.01, -0.02, 0.005, ...],
  "signals": [0.8, -0.3, 0.5, ...],
  "forward_returns": [0.01, -0.005, 0.008, ...],
  "training_returns": [0.02, -0.01, 0.015, ...],
  "window_size": 30
}
```

- `returns`: Strategy return series (required, minimum 20 elements).
- `signals`: Model signal series (optional, for IC decay detection).
- `forward_returns`: Actual forward returns (optional, for signal validation).
- `training_returns`: Training period returns (optional, for regime comparison).
- `window_size`: Rolling window size (5-200, default 30).

**Response:** `200 OK`, JSON:

```json
{
  "drift_score": {
    "score": 65.0,
    "grade": "C",
    "components": {
      "sharpe_decay": 0.7,
      "signal_aging": 0.5,
      "regime_mismatch": 0.6
    }
  },
  "sharpe_decay": {
    "detected": true,
    "cusum_value": 2.5,
    "severity": "moderate"
  },
  "signal_aging": {
    "detected": false,
    "ic_half_life": null
  },
  "regime_mismatch": {
    "detected": true,
    "severity": "mild"
  }
}
```

- `drift_score.score`: Composite drift score (0-100, higher = more drift).
- `drift_score.grade`: Letter grade (A-F; A = no drift, F = severe drift).

---

## Phase 6 — Kelly Criterion Position Sizing (M-PRD-052)

### POST /api/kelly/sizing

**Purpose:** Compute Kelly criterion position sizing. Supports binary (win rate + payoff ratio), general (return series), and from-trades (trade PnLs) methods.

**Request body:** JSON (provide one of three input sets):

```json
{
  "win_rate": 0.55,
  "payoff_ratio": 1.5,
  "fraction": 0.5,
  "method": "auto"
}
```

Or:

```json
{
  "trade_pnls": [100, -50, 200, 75, -30, ...],
  "starting_equity": 100000,
  "fraction": 0.5,
  "method": "auto"
}
```

Or:

```json
{
  "returns": [0.01, -0.02, 0.005, ...],
  "fraction": 0.5
}
```

- `win_rate` + `payoff_ratio`: Binary Kelly method.
- `trade_pnls`: From-trades method (auto-selects binary or general).
- `returns`: General Kelly method (mean/variance).
- `fraction` (0-1, default 0.5): Fractional Kelly multiplier.
- `starting_equity` (default 100,000): For PnL-to-return conversion.
- `method`: `binary`, `general`, or `auto` (default `auto`).

**Response:** `200 OK`, JSON:

```json
{
  "full_kelly": 0.183,
  "fractional_kelly": 0.092,
  "fraction": 0.5,
  "method": "binary",
  "edge": 0.075,
  "expected_growth_rate": 0.012
}
```

**Errors:** `400` if none of the input sets are provided.

---

### POST /api/kelly/ruin

**Purpose:** Compute Kelly sizing with ruin probability estimate.

**Request body:** Same as `/api/kelly/sizing`.

**Response:** `200 OK`, JSON:

```json
{
  "kelly": {
    "full_kelly": 0.183,
    "fractional_kelly": 0.092,
    "fraction": 0.5,
    "method": "binary"
  },
  "ruin": {
    "ruin_probability": 0.02,
    "expected_drawdown": 0.15,
    "kelly_adjusted_fraction": 0.08
  }
}
```

---

## Phase 6 — Tail Risk / CVaR Analytics (M-PRD-053)

### POST /api/tail-risk/analyze

**Purpose:** Comprehensive tail risk analysis: historical + parametric CVaR, EVT/GPD estimation, and stress tests.

**Request body:** JSON:

```json
{
  "returns": [0.01, -0.02, 0.005, -0.03, ...],
  "confidence": 0.95
}
```

- `returns`: Return series (required, minimum 10 elements).
- `confidence` (0.5-1.0, default 0.95): Confidence level for CVaR/VaR.

**Response:** `200 OK`, JSON with full report including `historical_cvar`, `parametric_cvar`, `evt_gpd`, `stress_tests`, and summary statistics.

---

### POST /api/tail-risk/cvar

**Purpose:** Compute historical and parametric CVaR (Conditional Value at Risk).

**Request body:** Same as `/api/tail-risk/analyze`.

**Response:** `200 OK`, JSON:

```json
{
  "historical": {
    "var": -0.025,
    "cvar": -0.035,
    "confidence": 0.95,
    "n_exceedances": 12
  },
  "parametric": {
    "var": -0.023,
    "cvar": -0.031,
    "confidence": 0.95,
    "method": "gaussian"
  }
}
```

---

### POST /api/tail-risk/stress-test

**Purpose:** Run stress test scenarios on return distribution.

**Request body:** Same as `/api/tail-risk/analyze`.

**Response:** `200 OK`, JSON:

```json
{
  "scenarios": [
    {
      "name": "2x_volatility",
      "var": -0.05,
      "cvar": -0.07,
      "impact_factor": 2.0
    }
  ]
}
```

---

## Phase 6 — Execution Algorithm Optimization (M-PRD-055)

### POST /api/exec-algos/compare

**Purpose:** Compare TWAP, VWAP, and optimal split execution algorithms side by side.

**Request body:** JSON:

```json
{
  "prices": [150.0, 150.1, 150.05, 150.2, ...],
  "volumes": [100, 150, 80, 200, ...],
  "total_order_size": 1000,
  "reference_price": 150.0,
  "kyle_lambda": 0.0001,
  "n_slices": 10
}
```

- `prices`: Price series (required, minimum 2 elements).
- `volumes`: Volume series (required, same length as prices).
- `total_order_size`: Total order size (required, > 0).
- `reference_price`: Decision price (default: first price).
- `kyle_lambda`: Kyle's lambda for optimal split (default 0.0001).
- `n_slices`: Number of slices (optional; auto-selects if omitted).

**Response:** `200 OK`, JSON:

```json
{
  "algorithms": {
    "twap": { "avg_price": 150.08, "slippage_bps": 5.3, "total_cost": 150080 },
    "vwap": { "avg_price": 150.06, "slippage_bps": 4.0, "total_cost": 150060 },
    "optimal_split": { "avg_price": 150.04, "slippage_bps": 2.7, "total_cost": 150040 }
  },
  "best": "optimal_split",
  "reference_price": 150.0
}
```

---

### POST /api/exec-algos/simulate

**Purpose:** Simulate a specific execution algorithm.

**Query params:**
- `algorithm`: `twap`, `vwap`, or `optimal_split` (default `twap`).

**Request body:** Same as `/api/exec-algos/compare`.

**Response:** `200 OK`, JSON with single algorithm result including `avg_price`, `slippage_bps`, `total_cost`, and per-slice fill details.

**Errors:** `400` if unknown algorithm.

---

### POST /api/exec-algos/optimal-split

**Purpose:** Compute optimal order splitting using Kyle's lambda (standalone, no price series needed).

**Query params:**
- `total_size` (required, > 0): Total order size.
- `kyle_lambda` (required, ≥ 0): Kyle's lambda.
- `n_slices` (default 10, ≥ 1): Number of slices.
- `reference_price` (default 1.0, > 0): Reference price for bps calculation.

**Response:** `200 OK`, JSON with slice sizes, expected impact per slice, total expected cost in bps, and optimal allocation.

---

## Phase 6 — Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MENTAT_RETENTION_JOBS_TTL_DAYS` | `90` | Data retention TTL for job store records |
| `MENTAT_RETENTION_EXECUTIONS_TTL_DAYS` | `180` | TTL for execution results |
| `MENTAT_RETENTION_ALERTS_TTL_DAYS` | `60` | TTL for alerts |
| `MENTAT_RETENTION_SNAPSHOTS_TTL_DAYS` | `365` | TTL for performance snapshots |
| `MENTAT_SCHEDULER_LEADER_CHECK_INTERVAL` | `300` | Leader check interval (seconds) |
| `MENTAT_SCHEDULER_EXECUTION_CHECK_INTERVAL` | `600` | Execution check interval (seconds) |
| `MENTAT_SCHEDULER_RETENTION_PURGE_INTERVAL` | `86400` | Retention purge interval (seconds) |
| `MENTAT_AUTO_PROMOTE` | `false` | Auto-promote challenger when A/B test prefers it |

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

**Purpose:** Submit a strategy inference job. Runs `build_strategy_inference_bundle()` synchronously and returns the completed job record.

**Request body:** JSON:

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

- `trade_data_path`: Path to trade data CSV/JSON/Parquet (required).
- `name`: Optional job name (auto-generated if omitted).
- `alpha`: Significance level (default 0.05; must be 0 < alpha < 1).
- `run_rules`: Run rule extraction (default true).
- `run_validation`: Run walk-forward validation (default true).
- `n_folds`: Number of CV folds (default 5; must be ≥ 2).
- `max_depth`: Max decision tree depth (default 4; must be ≥ 1).
- `n_placebo_shuffles`: Number of placebo shuffles (default 100; must be ≥ 10).
- `max_delay_steps`: Max delay steps for latency sensitivity (default 10; must be ≥ 1).
- `random_state`: Random seed (default 42).
- `output_dir`: Custom output directory (default: auto).

**Response:** `200 OK`, JSON:

```json
{
  "id": "a1b2c3d4e5f6",
  "status": "completed",
  "name": "my_inference",
  "created_at": "2026-03-03T12:00:00+00:00",
  "request": { "...full request params..." },
  "bundle_path": "/path/to/bundle",
  "n_trades": 500,
  "win_rate": 0.58,
  "n_significant": 3,
  "account_stats": { "...account_stats.json contents..." },
  "hypothesis_results": { "...hypothesis_results.json contents..." }
}
```

- `id`: 12-character hex job identifier.
- `status`: `completed` or `failed`.
- `bundle_path`: Path to output bundle directory (completed jobs only).
- `n_trades`: Number of trades from account stats.
- `win_rate`: Win rate from account stats.
- `n_significant`: Count of statistically significant hypotheses.
- `account_stats`: Full contents of `account_stats.json` from the bundle.
- `hypothesis_results`: Full contents of `hypothesis_results.json` from the bundle.
- `error`: Error message string (failed jobs only).

**Errors:**
- `400` if `trade_data_path` file not found.

---

### GET /api/inference/jobs

**Purpose:** List inference jobs (newest first, summary fields only).

**Response:** `200 OK`, JSON:

```json
[
  {
    "id": "a1b2c3d4e5f6",
    "status": "completed",
    "name": "my_inference",
    "created_at": "2026-03-03T12:00:00+00:00",
    "n_trades": 500,
    "win_rate": 0.58,
    "n_significant": 3
  }
]
```

Returns an empty array if no jobs exist.

---

### GET /api/inference/jobs/{id}

**Purpose:** Get full detail for an inference job, including `bundle_path`, `request`, `account_stats`, and `hypothesis_results`.

**Response:** `200 OK` — full job record (same structure as POST response).

**Errors:** `404` — `"Inference job not found: {job_id}"`.

---

### POST /api/inference/jobs/{id}/promote

**Purpose:** Promote a completed inference job to a strategy artifact bundle.

**Response:** `200 OK`, JSON:

```json
{
  "job_id": "a1b2c3d4e5f6",
  "artifact_path": "/path/to/artifact",
  "status": "promoted"
}
```

**Errors:**
- `404` — `"Inference job not found: {job_id}"`.
- `400` — `"Only completed jobs can be promoted"`.
- `500` — `"Promotion failed: {error}"`.

**Env:** `MENTAT_INFERENCE_JOBS_PATH` — path for persisted inference jobs JSON (default: `.mentat/inference_jobs.json`). Max 1,000 jobs in memory; oldest evicted when limit exceeded.

---

## Phase 5d — Ruin Analysis API (M-PRD-042)

### POST /api/ruin/analyze

**Purpose:** Submit a ruin analysis job. Runs `build_ruin_bundle()` synchronously and returns the completed job record.

**Request body:** JSON:

```json
{
  "trade_pnls": [100.0, -50.0, 200.0, 75.0, -30.0],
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

- `trade_pnls`: Array of trade PnL values (required; minimum 2 elements).
- `name`: Optional job name (auto-generated as `ruin_{id}` if omitted).
- `starting_equity`: Initial equity (default 100,000; must be > 0).
- `n_runs`: Number of Monte Carlo simulation runs (default 1,000; must be ≥ 10).
- `block_length`: Block length for bootstrap resampling (default 5; must be ≥ 1).
- `ruin_threshold`: Fraction of equity loss that constitutes ruin (default 0.5; must be 0 < x < 1).
- `fractions`: Optional custom position fractions for sizing analysis.
- `scenarios`: Optional stress-test scenario definitions.
- `seed`: Random seed (default 42).
- `output_dir`: Custom output directory (default: auto).

**Response:** `200 OK`, JSON:

```json
{
  "id": "b2c3d4e5f6a7",
  "status": "completed",
  "name": "ruin_b2c3d4e5f6a7",
  "created_at": "2026-03-03T12:00:00+00:00",
  "request": { "...full request params..." },
  "bundle_path": "/path/to/bundle",
  "n_trades": 500,
  "moderate_fraction": 0.15,
  "ruin_curve": {
    "trade_stats": { "n_trades": 500 },
    "sizing_bands": { "moderate": 0.15 }
  }
}
```

- `id`: 12-character hex job identifier.
- `status`: `completed` or `failed`.
- `bundle_path`: Path to output bundle directory (completed jobs only).
- `n_trades`: Number of trades analyzed.
- `moderate_fraction`: Moderate position fraction from sizing bands.
- `ruin_curve`: Full ruin analysis results (trade stats, sizing bands, ruin probabilities).
- `error`: Error message string (failed jobs only).

**Errors:**
- `422` if `trade_pnls` has fewer than 2 elements (Pydantic validation).

---

### GET /api/ruin/jobs

**Purpose:** List ruin analysis jobs (newest first, summary fields only — excludes `ruin_curve`).

**Response:** `200 OK`, JSON:

```json
[
  {
    "id": "b2c3d4e5f6a7",
    "status": "completed",
    "name": "ruin_b2c3d4e5f6a7",
    "created_at": "2026-03-03T12:00:00+00:00",
    "n_trades": 500,
    "moderate_fraction": 0.15
  }
]
```

Returns an empty array if no jobs exist.

---

### GET /api/ruin/jobs/{id}

**Purpose:** Get full detail for a ruin analysis job, including `ruin_curve` and `request`.

**Response:** `200 OK` — full job record (same structure as POST response).

**Errors:** `404` — `"Ruin job not found: {job_id}"`.

**Env:** `MENTAT_RUIN_JOBS_PATH` — path for persisted ruin jobs JSON (default: `.mentat/ruin_jobs.json`). Max 500 jobs in memory; oldest evicted when limit exceeded.

---

## Phase 5d — Artifact File Serving

### GET /api/artifacts/{bundle_name}/files/{filename}

**Purpose:** Serve a JSON file from an artifact bundle directory. Used by Crank Control to fetch bundle artifacts (e.g. `ruin_curve.json`, `account_stats.json`).

**Path parameters:**
- `bundle_name`: Bundle directory name (no path separators or `..`).
- `filename`: JSON filename to serve (must end with `.json`; no path separators or `..`).

**Security:** Rejects path traversal (`..`, `/`, `\` in path components). Only serves `.json` files.

**Response:** `200 OK` — parsed JSON content of the file.

**Errors:**
- `400` — `"Invalid path component"` (path traversal attempt) or `"Only .json files can be served"`.
- `404` — `"File not found: {bundle_name}/{filename}"`.
- `500` — `"Failed to read file: {error}"` (JSON decode or I/O failure).

**Env:** `MENTAT_ARTIFACTS_DIR` — base directory for artifact bundles (default: `./artifacts`).

---

## Phase 5d — Microstructure Completion (M-PRD-043)

### POST /api/microstructure/slippage-calibrate

**Purpose:** Calibrate a slippage regression model from observed trade data. Fits: `slippage = β₀ + β₁·log(size) + β₂·spread + β₃·(1/depth) + β₄·volatility`.

**Request body:** JSON:

```json
{
  "order_sizes": [100, 200, 500, 1000, "..."],
  "spreads_bps": [5.0, 6.0, 4.5, 8.0, "..."],
  "depths": [50000, 45000, 60000, 30000, "..."],
  "volatilities": [0.15, 0.18, 0.12, 0.25, "..."],
  "actual_slippage_bps": [3.0, 5.0, 2.5, 12.0, "..."]
}
```

- All 5 arrays required, equal length, minimum 20 elements.
- `order_sizes`: Observed trade sizes.
- `spreads_bps`: Bid-ask spread in basis points at time of trade.
- `depths`: Market depth at time of trade.
- `volatilities`: Realized volatility at time of trade.
- `actual_slippage_bps`: Observed slippage in basis points.

**Response:** `200 OK`, JSON:

```json
{
  "coefficients": {
    "intercept": 1.5,
    "log_size": 0.8,
    "spread_bps": 0.45,
    "inv_depth": 250.0,
    "volatility": 15.0
  },
  "r_squared": 0.78,
  "mae_bps": 2.5,
  "n_observations": 500,
  "feature_names": ["intercept", "log_size", "spread_bps", "inv_depth", "volatility"]
}
```

- `coefficients`: Regression coefficients for each feature.
- `r_squared`: Regression fit quality (0–1).
- `mae_bps`: Mean absolute error in basis points.
- `n_observations`: Valid observations after filtering NaN/inf.
- `feature_names`: Feature names matching coefficient keys.

**Errors:**
- `400` — array lengths mismatch, fewer than 20 valid observations after filtering, or singular matrix.
- `422` — any array has fewer than 20 elements (Pydantic validation).

---

### POST /api/microstructure/rolling-kyle-lambda

**Purpose:** Compute Kyle's lambda (price impact coefficient) over a rolling window.

**Request body:** JSON:

```json
{
  "prices": [150.0, 150.1, 150.05, 150.2, "..."],
  "volumes": [100, 150, 80, 200, "..."],
  "sides": [1, -1, -1, 1, "..."],
  "window": 100,
  "min_observations": 30
}
```

- `prices`: Price series (required; minimum 2 elements).
- `volumes`: Volume series (required; same length as prices).
- `sides`: Optional trade signs (+1 buy, −1 sell). Inferred via tick rule if omitted.
- `window`: Rolling window size (default 100; must be ≥ 2).
- `min_observations`: Minimum observations per window (default 30; must be ≥ 2).

**Response:** `200 OK`, JSON:

```json
[
  {
    "index": 99,
    "lambda_estimate": 0.00025,
    "r_squared": 0.72,
    "n_observations": 100
  },
  {
    "index": 100,
    "lambda_estimate": 0.00028,
    "r_squared": 0.68,
    "n_observations": 100
  }
]
```

- One entry per rolling window that meets `min_observations` threshold.
- `index`: Window end index (0-based).
- `lambda_estimate`: Kyle's lambda for this window.
- `r_squared`: Regression fit quality.
- `n_observations`: Valid observations in this window.

**Errors:**
- `400` — array lengths mismatch, input exceeds 10,000 points, or ValueError.

---

## SSE Event Streaming (Phase 7)

### GET /api/events/stream

**Purpose:** Server-Sent Events (SSE) stream of real-time events from the in-process event bus. Supports filtering by event type and replay from a specific event ID.

**Query params:**
- `types` (optional): Comma-separated event types to filter (e.g. `drift.alert,promotion.decided`).
- `since_id` (optional): Replay events after this event ID (for reconnection).

**Response:** `200 OK`, `text/event-stream`:

```
id:evt_001
event:drift.alert
data:{"model_id":"my_model","severity":"critical","timestamp":"2026-03-04T10:00:00Z"}

:keepalive

id:evt_002
event:promotion.decided
data:{"model_id":"my_model","action":"promoted","auto_promoted":true}

```

**Event types (15):**
`trade.ingested`, `trade.settled`, `drift.alert`, `retrain.requested`, `retrain.approved`, `retrain.stage_changed`, `retrain.completed`, `retrain.failed`, `promotion.decided`, `promotion.rolled_back`, `ab_test.completed`, `scheduler.job_completed`, `scheduler.job_failed`, `snapshot.aggregated`, `model.exported`

**Reconnection protocol:**
1. Client stores last received `id:` value.
2. On disconnect, reconnect with `?since_id=<last_id>`.
3. Server replays missed events from ring buffer (max 5000).
4. Keepalive comment (`:keepalive\n\n`) every 30 seconds.

**Errors:** `503` if event bus not initialized.

---

### GET /api/events/history

**Purpose:** JSON array of recent events from the ring buffer. Useful for initial page load before connecting to SSE.

**Query params:**
- `types` (optional): Comma-separated event types to filter.
- `limit` (1-1000, default 50): Max events to return.

**Response:** `200 OK`, JSON:

```json
{
  "events": [
    {
      "id": "evt_001",
      "type": "drift.alert",
      "data": {"model_id": "my_model", "severity": "critical"},
      "timestamp": "2026-03-04T10:00:00Z"
    }
  ],
  "count": 1
}
```

**Errors:** `503` if event bus not initialized.

---

### GET /api/events/types

**Purpose:** List all supported event type values.

**Response:** `200 OK`, JSON:

```json
{
  "types": [
    "trade.ingested",
    "trade.settled",
    "drift.alert",
    "retrain.requested",
    "retrain.approved",
    "retrain.stage_changed",
    "retrain.completed",
    "retrain.failed",
    "promotion.decided",
    "promotion.rolled_back",
    "ab_test.completed",
    "scheduler.job_completed",
    "scheduler.job_failed",
    "snapshot.aggregated",
    "model.exported"
  ]
}
```

---

## Model Governance (Phase 7)

### GET /api/governance/audit-log

**Purpose:** Query the immutable governance audit log. Filterable by entity, event type, and time range.

**Query params:**
- `entity_id` (optional): Filter by entity (model) ID.
- `event_type` (optional): Filter by event type.
- `since` (optional): ISO timestamp lower bound.
- `limit` (1-1000, default 100): Max entries.

**Response:** `200 OK`, JSON:

```json
{
  "entries": [
    {
      "id": 1,
      "entity_id": "my_model_v1",
      "event_type": "model.promoted",
      "details": {"from": "challenger", "to": "champion"},
      "correlation_id": "corr_001",
      "created_at": "2026-03-04T10:00:00Z"
    }
  ],
  "count": 1
}
```

---

### GET /api/governance/lineage/{model_id}

**Purpose:** Get the lineage chain for a model — ordered list of parent models back to the root.

**Response:** `200 OK`, JSON:

```json
{
  "model_id": "my_model_v3",
  "chain": [
    {"model_id": "my_model_v1", "dataset_hash": "abc123", "config_hash": "def456", "created_at": "2026-03-01T..."},
    {"model_id": "my_model_v2", "parent_id": "my_model_v1", "dataset_hash": "abc124", "created_at": "2026-03-02T..."},
    {"model_id": "my_model_v3", "parent_id": "my_model_v2", "dataset_hash": "abc125", "created_at": "2026-03-04T..."}
  ]
}
```

**Errors:** `404` if model_id not found in lineage records.

---

### GET /api/governance/lineage/{model_id}/graph

**Purpose:** Get the full lineage DAG (directed acyclic graph) for visualization. Returns root, nodes, and edges suitable for graph rendering.

**Response:** `200 OK`, JSON:

```json
{
  "root": "my_model_v1",
  "nodes": [
    {"model_id": "my_model_v1", "created_at": "2026-03-01T..."},
    {"model_id": "my_model_v2", "parent_id": "my_model_v1", "created_at": "2026-03-02T..."}
  ],
  "edges": [
    {"from": "my_model_v1", "to": "my_model_v2"}
  ]
}
```

**Errors:** `404` if model_id not found.

---

### GET /api/governance/model-cards

**Purpose:** List all model cards (auto-generated or manually created).

**Response:** `200 OK`, JSON array:

```json
[
  {
    "model_id": "my_model_v1",
    "name": "my_model_v1",
    "description": "XGBoost binary classifier for BTC/USDT",
    "metrics": {"accuracy": 0.72, "sharpe": 1.45},
    "created_at": "2026-03-01T...",
    "updated_at": "2026-03-04T..."
  }
]
```

---

### GET /api/governance/model-cards/{model_id}

**Purpose:** Get a single model card by model ID.

**Response:** `200 OK`, JSON:

```json
{
  "model_id": "my_model_v1",
  "name": "my_model_v1",
  "description": "XGBoost binary classifier for BTC/USDT",
  "metrics": {"accuracy": 0.72, "sharpe": 1.45},
  "features": ["spread_bps", "mid_price_return_5s"],
  "training_data": {"rows": 50000, "date_range": "2025-01-01 to 2026-02-28"},
  "created_at": "2026-03-01T...",
  "updated_at": "2026-03-04T..."
}
```

**Errors:** `404` if model_id not found.

---

### POST /api/governance/model-cards/{model_id}

**Purpose:** Create or update a model card. Upserts by model_id.

**Request body:** JSON:

```json
{
  "name": "my_model_v1",
  "description": "XGBoost binary classifier for BTC/USDT",
  "metrics": {"accuracy": 0.72, "sharpe": 1.45},
  "features": ["spread_bps", "mid_price_return_5s"],
  "training_data": {"rows": 50000}
}
```

**Response:** `200 OK`, the upserted model card JSON.

---

### GET /api/governance/promotion-decisions

**Purpose:** List promotion decisions (champion vs challenger evaluations).

**Query params:**
- `limit` (1-500, default 50): Max decisions.

**Response:** `200 OK`, JSON array:

```json
[
  {
    "decision_id": "dec_001",
    "champion_id": "my_model_v1",
    "challenger_id": "my_model_v2",
    "action": "promoted",
    "auto_promoted": true,
    "metrics": {"champion_sharpe": 1.2, "challenger_sharpe": 1.8},
    "decided_at": "2026-03-04T10:00:00Z"
  }
]
```

---

### GET /api/governance/promotion-decisions/{decision_id}

**Purpose:** Get a specific promotion decision by ID.

**Response:** `200 OK`, JSON (same shape as list item).

**Errors:** `404` if decision_id not found.

---

## Optimal Order Splitting Response Schema

The `POST /api/exec-algos/optimal-split` endpoint returns:

```json
{
  "total_size": 10000.0,
  "n_slices": 10,
  "kyle_lambda": 0.0001,
  "optimal_slice_sizes": [1000.0, 1000.0, 1000.0, "..."],
  "expected_total_impact_bps": 4.5,
  "naive_impact_bps": 50.0,
  "impact_savings_bps": 45.5
}
```

- `total_size`: Original order size.
- `n_slices`: Number of time slices used.
- `kyle_lambda`: Kyle's lambda (price impact coefficient) used.
- `optimal_slice_sizes`: Array of optimal sizes per slice.
- `expected_total_impact_bps`: Expected total market impact with splitting (basis points).
- `naive_impact_bps`: Impact if executed all at once (basis points).
- `impact_savings_bps`: Cost savings from splitting (basis points).

---

## Phase 12 Endpoints

### GET /api/migrations/status

**Purpose:** Get migration status for all databases (governance, execution, retraining, monitor).

**Response:** `200 OK`, JSON:

```json
{
  "databases": {
    "governance": {
      "current_version": 3,
      "pending_migrations": 0,
      "last_applied": "2026-03-15T12:00:00Z",
      "status": "up_to_date"
    },
    "execution": {
      "current_version": 2,
      "pending_migrations": 1,
      "last_applied": "2026-03-14T10:00:00Z",
      "status": "pending"
    },
    "retraining": {
      "current_version": 1,
      "pending_migrations": 0,
      "last_applied": "2026-03-10T08:00:00Z",
      "status": "up_to_date"
    },
    "monitor": {
      "current_version": 2,
      "pending_migrations": 0,
      "last_applied": "2026-03-12T14:30:00Z",
      "status": "up_to_date"
    }
  }
}
```

**Errors:** None (returns error object per database on failure).

---

## Alerting Pipeline (M-PRD-108)

### GET /api/alerting/rules

**Purpose:** List all alert rules.

**Response:** `200 OK`, JSON:

```json
{
  "rules": [
    {
      "rule_id": "drift-alert-1",
      "name": "Drift Threshold Alert",
      "event_type_pattern": "drift.*",
      "severity_min": "warning",
      "cooldown_seconds": 300,
      "enabled": true,
      "destinations": [
        {
          "destination_type": "webhook",
          "url": "https://hooks.slack.com/...",
          "headers": { "Authorization": "Bearer token" }
        }
      ]
    }
  ],
  "enabled": true
}
```

**Errors:**
- `503` if alerting not enabled (set `MENTAT_ALERTING_ENABLED=true`).

---

### POST /api/alerting/rules

**Purpose:** Add or update an alert rule.

**Request body:** JSON:

```json
{
  "rule_id": "drift-alert-1",
  "name": "Drift Threshold Alert",
  "event_type_pattern": "drift.*",
  "severity_min": "warning",
  "cooldown_seconds": 300,
  "enabled": true,
  "destinations": [
    {
      "destination_type": "webhook",
      "url": "https://hooks.slack.com/...",
      "headers": { "Authorization": "Bearer token" }
    }
  ]
}
```

**Response:** `200 OK`, JSON:

```json
{
  "rule_id": "drift-alert-1",
  "status": "added"
}
```

**Errors:**
- `503` if alerting not enabled.

---

### DELETE /api/alerting/rules/{rule_id}

**Purpose:** Delete an alert rule.

**Response:** `200 OK`, JSON:

```json
{
  "rule_id": "drift-alert-1",
  "status": "removed"
}
```

**Errors:**
- `404` if rule not found.
- `503` if alerting not enabled.

---

### POST /api/alerting/test

**Purpose:** Test alert dispatch by publishing a test event to the event bus.

**Request body:** JSON:

```json
{
  "event_type": "drift.alert",
  "payload": {
    "test": true,
    "severity": "warning",
    "message": "Test alert from API"
  }
}
```

**Response:** `200 OK`, JSON:

```json
{
  "status": "published",
  "event_type": "drift.alert"
}
```

**Errors:**
- `503` if event bus not initialized.

---

### GET /api/alerting/stats

**Purpose:** Get alerting pipeline statistics (uptime, rules count, events dispatched, errors).

**Response:** `200 OK`, JSON:

```json
{
  "enabled": true,
  "running": true,
  "uptime_seconds": 3600,
  "total_rules": 5,
  "active_rules": 4,
  "events_received": 150,
  "events_dispatched": 120,
  "dispatch_failures": 2,
  "last_event_at": "2026-03-15T12:30:00Z"
}
```

**Errors:** None (returns `enabled: false, running: false` if not initialized).

---

## Dragonfly Bridge (M-PRD-112)

### GET /api/dragonfly/subscriber/status

**Purpose:** Get Dragonfly subscriber connection status, per-channel message counts, and running state.

**Response:** `200 OK`, JSON:

```json
{
  "enabled": true,
  "running": true,
  "connection_state": "connected",
  "uptime_seconds": 7200,
  "total_messages_received": 45000,
  "channel_stats": {
    "crank:regime": {
      "messages_received": 12000,
      "last_message_at": "2026-03-15T12:59:30Z"
    },
    "crank:risk": {
      "messages_received": 15000,
      "last_message_at": "2026-03-15T12:59:45Z"
    },
    "crank:markets": {
      "messages_received": 18000,
      "last_message_at": "2026-03-15T12:59:55Z"
    }
  },
  "error_count": 0,
  "reconnect_attempts": 0
}
```

**Errors:** None (returns `enabled: false, running: false` if Redis not installed).

---

### GET /api/dragonfly/state

**Purpose:** Get current CrankStateCache snapshot containing regime, risk metrics, and markets state.

**Response:** `200 OK`, JSON:

```json
{
  "available": true,
  "regime": "low_volatility",
  "regime_confidence": 0.92,
  "risk_level": "medium",
  "risk_score": 65,
  "portfolio_equity": 500000.0,
  "portfolio_pnl": 25000.0,
  "max_drawdown": 0.08,
  "sharpe_ratio": 1.45,
  "markets": {
    "BTC": {
      "price": 42500.0,
      "volatility": 0.15,
      "bias": "bullish"
    },
    "ETH": {
      "price": 2300.0,
      "volatility": 0.18,
      "bias": "neutral"
    }
  },
  "timestamp": "2026-03-15T12:59:55Z"
}
```

**Errors:** None (returns `available: false` if Redis not installed or cache empty).

---

## Regime-Aware Position Sizing (M-PRD-116)

### POST /api/backtest/regime-sizing

**Purpose:** Analyze regime-aware position sizing for a set of trades to optimize risk across market conditions.

**Request body:** JSON:

```json
{
  "config": {
    "regime_multipliers": {
      "normal": 1.0,
      "high_volatility": 0.5,
      "drawdown": 0.25
    },
    "drawdown_threshold_pct": 10.0,
    "drawdown_max_pct": 25.0,
    "use_per_regime_kelly": false,
    "kelly_fraction": 0.5,
    "use_vol_forecast": false
  },
  "trades": [
    {
      "regime": "normal",
      "base_size": 100.0,
      "fill_price": 42500.0,
      "pnl": 1250.0
    },
    {
      "regime": "high_volatility",
      "base_size": 100.0,
      "fill_price": 42400.0,
      "pnl": -850.0
    }
  ],
  "starting_equity": 100000.0
}
```

**Response:** `200 OK`, JSON:

```json
{
  "results": [
    {
      "regime": "normal",
      "base_size": 100.0,
      "adjusted_size": 100.0,
      "equity_before": 100000.0
    },
    {
      "regime": "high_volatility",
      "base_size": 100.0,
      "adjusted_size": 50.0,
      "equity_before": 101250.0
    }
  ],
  "final_equity": 100400.0,
  "sizing_summary": {
    "total_base_size": 200.0,
    "total_adjusted_size": 150.0,
    "avg_multiplier": 0.75
  },
  "per_regime_kelly": {
    "normal": 0.55,
    "high_volatility": 0.25
  }
}
```

---

## Feature Store (M-PRD-118)

### GET /api/features/registry

**Purpose:** List all registered features with optional status and limit filters.

**Query params:**
- `status` (optional): Filter by feature status (e.g., `active`, `deprecated`).
- `limit` (optional, default 1000): Max features to return (1-10000).

**Response:** `200 OK`, JSON:

```json
{
  "features": [
    {
      "name": "close_price",
      "description": "Closing price",
      "data_type": "float64",
      "source": "binance",
      "status": "active",
      "created_at": "2026-03-01T10:00:00Z",
      "metadata": {
        "decimals": 2,
        "unit": "USD"
      }
    },
    {
      "name": "volume_24h",
      "description": "24-hour trading volume",
      "data_type": "float64",
      "source": "binance",
      "status": "active",
      "created_at": "2026-03-02T10:00:00Z",
      "metadata": {}
    }
  ],
  "count": 2
}
```

---

### POST /api/features/registry

**Purpose:** Register a new feature in the feature store.

**Request body:** JSON:

```json
{
  "name": "rsi_14",
  "description": "Relative Strength Index (14-period)",
  "data_type": "float64",
  "source": "computed",
  "metadata": {
    "period": 14,
    "normalized": true
  }
}
```

**Response:** `200 OK`, JSON:

```json
{
  "name": "rsi_14",
  "feature_id": "f_rsi_14_1234",
  "status": "registered",
  "created_at": "2026-03-15T12:30:00Z"
}
```

**Errors:**
- `400` if name not provided.

---

### GET /api/features/registry/{name}

**Purpose:** Get a specific feature definition by name.

**Response:** `200 OK`, JSON (same as list item).

**Errors:**
- `404` if feature not found.

---

### POST /api/features/registry/seed

**Purpose:** Seed default features from FEATURE_NAMES constant.

**Response:** `200 OK`, JSON:

```json
{
  "seeded": 42
}
```

---

### GET /api/features/sets

**Purpose:** List all feature sets.

**Response:** `200 OK`, JSON:

```json
{
  "feature_sets": [
    {
      "name": "core_technical",
      "description": "Core technical indicators",
      "feature_names": ["close_price", "volume_24h", "rsi_14"],
      "created_at": "2026-03-01T10:00:00Z"
    },
    {
      "name": "liquidity",
      "description": "Liquidity indicators",
      "feature_names": ["bid_ask_spread", "order_book_depth"],
      "created_at": "2026-03-05T10:00:00Z"
    }
  ],
  "count": 2
}
```

---

### POST /api/features/sets

**Purpose:** Create a feature set grouping multiple features.

**Request body:** JSON:

```json
{
  "name": "volatility",
  "description": "Volatility-related features",
  "feature_names": ["rsi_14", "atr_20", "bollinger_bands"]
}
```

**Response:** `200 OK`, JSON:

```json
{
  "name": "volatility",
  "feature_set_id": "fs_volatility_5678",
  "status": "created",
  "created_at": "2026-03-15T12:30:00Z"
}
```

**Errors:**
- `400` if name not provided.

---

### POST /api/features/values

**Purpose:** Store feature values for an entity (time-series ingestion).

**Request body:** JSON:

```json
{
  "feature_id": "f_close_price",
  "entity_id": "BTC",
  "values": [
    [1710500400000, 42500.0],
    [1710500460000, 42520.5],
    [1710500520000, 42510.0]
  ]
}
```

- `values`: Array of `[timestamp_ms, value]` tuples.

**Response:** `200 OK`, JSON:

```json
{
  "stored": 3
}
```

**Errors:**
- `400` if feature_id, entity_id, or values not provided.

---

### GET /api/features/values

**Purpose:** Query feature values (point-in-time or range).

**Query params:**
- `entity_id` (required): Entity identifier.
- `feature_names` (optional): Comma-separated feature names.
- `as_of_ms` (optional): Timestamp in milliseconds for point-in-time query.
- `start_ms`, `end_ms` (optional): Range query bounds.

**Response (point-in-time):** `200 OK`, JSON:

```json
{
  "entity_id": "BTC",
  "as_of_ms": 1710500400000,
  "values": {
    "close_price": 42500.0,
    "volume_24h": 25000000.0,
    "rsi_14": 65.5
  }
}
```

**Response (range):** `200 OK`, JSON:

```json
{
  "entity_id": "BTC",
  "values": {
    "close_price": [
      [1710500400000, 42500.0],
      [1710500460000, 42520.5],
      [1710500520000, 42510.0]
    ],
    "volume_24h": [
      [1710500400000, 25000000.0],
      [1710500460000, 25100000.0],
      [1710500520000, 25050000.0]
    ]
  },
  "mode": "range"
}
```

**Errors:**
- `400` if neither as_of_ms nor start_ms+end_ms provided.

---

## Walk-Forward Optimization (M-PRD-115)

### POST /api/backtest/walk-forward

**Purpose:** Run walk-forward optimization across time windows for model validation.

**Request body:** JSON:

```json
{
  "data_path": "data/snapshots.parquet",
  "feature_names": ["close_price", "volume_24h", "rsi_14"],
  "config": {
    "n_windows": 5,
    "window_mode": "anchored",
    "train_ratio": 0.7,
    "param_grid": {
      "C": [0.1, 1.0, 10.0],
      "alpha": [0.001, 0.01]
    },
    "scoring_metric": "sharpe_ratio",
    "estimator": "logistic"
  }
}
```

**Response:** `200 OK`, JSON:

```json
{
  "n_windows": 5,
  "window_results": [
    {
      "window_idx": 0,
      "train_size": 700,
      "test_size": 300,
      "best_params": {
        "C": 1.0,
        "alpha": 0.01
      },
      "best_score": 1.23,
      "out_of_sample_sharpe": 0.95
    }
  ],
  "aggregate_sharpe": 0.98,
  "aggregate_sortino": 1.15,
  "consistency": 0.92,
  "parameter_stability": {
    "C": {
      "mean": 1.0,
      "std": 0.33
    },
    "alpha": {
      "mean": 0.01,
      "std": 0.003
    }
  }
}
```

---

## Portfolio-Level Backtesting (M-PRD-117)

### POST /api/backtest/portfolio

**Purpose:** Run portfolio-level backtest across multiple strategies with allocation and rebalancing.

**Request body:** JSON:

```json
{
  "config": {
    "allocation_method": "equal_weight",
    "rebalance_frequency": 20,
    "starting_equity": 100000.0,
    "correlation_lookback": 60
  },
  "strategy_results": [
    {
      "strategy_id": "strategy_a",
      "returns": [0.01, -0.005, 0.015, ...],
      "weight": 0.5
    },
    {
      "strategy_id": "strategy_b",
      "returns": [0.008, 0.002, 0.012, ...],
      "weight": 0.5
    }
  ]
}
```

**Response:** `200 OK`, JSON:

```json
{
  "portfolio_sharpe": 1.45,
  "portfolio_sortino": 1.72,
  "portfolio_max_drawdown": 0.12,
  "portfolio_net_pnl": 15000.0,
  "strategy_contributions": [
    {
      "strategy_id": "strategy_a",
      "pnl": 8000.0,
      "sharpe": 1.2,
      "correlation_to_portfolio": 0.85
    },
    {
      "strategy_id": "strategy_b",
      "pnl": 7000.0,
      "sharpe": 1.3,
      "correlation_to_portfolio": 0.90
    }
  ],
  "rebalances": 5,
  "final_weights": {
    "strategy_a": 0.48,
    "strategy_b": 0.52
  }
}
```

---

## Streaming Feature Computation (M-PRD-119)

### POST /api/features/ingest

**Purpose:** Ingest a market snapshot and compute features in real-time.

**Request body:** JSON:

```json
{
  "entity_id": "BTC",
  "snapshot": {
    "timestamp_ms": 1710500400000,
    "close": 42500.0,
    "volume": 1000.0,
    "bid": 42495.0,
    "ask": 42505.0,
    "open_interest": 50000.0
  }
}
```

**Response:** `200 OK`, JSON:

```json
{
  "entity_id": "BTC",
  "computed": true,
  "features": {
    "close_price": 42500.0,
    "volume_24h": 25000000.0,
    "rsi_14": 65.5,
    "atr_20": 325.0,
    "bid_ask_spread": 10.0
  }
}
```

**Errors:**
- `400` if entity_id not provided.

---

### GET /api/features/engine/status

**Purpose:** Get streaming feature engine status and per-entity buffer statistics.

**Response:** `200 OK`, JSON:

```json
{
  "running": true,
  "uptime_seconds": 1800,
  "total_entities": 50,
  "total_snapshots_ingested": 45000,
  "entities": {
    "BTC": {
      "buffer_size": 250,
      "last_snapshot_at": "2026-03-15T12:59:55Z",
      "snapshots_received": 1000,
      "features_computed": 980
    },
    "ETH": {
      "buffer_size": 180,
      "last_snapshot_at": "2026-03-15T12:59:50Z",
      "snapshots_received": 950,
      "features_computed": 920
    }
  }
}
```

---

## Feature Serving API (M-PRD-120)

### GET /api/features/latest/{entity_id}

**Purpose:** Get latest features for an entity with multi-tier lookup: cache -> streaming engine -> DB fallback.

**Query params:**
- `model_name` (optional): Filter features for a specific model.

**Response:** `200 OK`, JSON:

```json
{
  "entity_id": "BTC",
  "features": {
    "close_price": 42500.0,
    "volume_24h": 25000000.0,
    "rsi_14": 65.5,
    "bid_ask_spread": 10.0
  },
  "source": "cache",
  "served_at": "2026-03-15T12:59:55.123Z"
}
```

- `source`: `cache`, `streaming`, or `none`.

---

### GET /api/features/historical

**Purpose:** Get historical features (point-in-time or range queries).

**Query params:**
- `entity_id` (required): Entity identifier.
- `feature_names` (optional): Comma-separated feature names.
- `as_of_ms` (optional): Timestamp in milliseconds for point-in-time query.
- `start_ms`, `end_ms` (optional): Range query bounds.

**Response (point-in-time):** `200 OK`, JSON:

```json
{
  "entity_id": "BTC",
  "as_of_ms": 1710500400000,
  "values": {
    "close_price": 42500.0,
    "volume_24h": 25000000.0,
    "rsi_14": 65.5
  },
  "mode": "point_in_time"
}
```

**Response (range):** `200 OK`, JSON:

```json
{
  "entity_id": "BTC",
  "values": {
    "close_price": [
      [1710500400000, 42500.0],
      [1710500460000, 42520.5],
      [1710500520000, 42510.0]
    ],
    "volume_24h": [
      [1710500400000, 25000000.0],
      [1710500460000, 25100000.0],
      [1710500520000, 25050000.0]
    ]
  },
  "mode": "range"
}
```

**Errors:**
- `400` if neither as_of_ms nor start_ms+end_ms provided.

---

### GET /api/features/serving/metrics

**Purpose:** Get feature serving performance metrics (latencies, cache hit rates, contract validity).

**Response:** `200 OK`, JSON:

```json
{
  "serving": {
    "total_requests": 45000,
    "cache_hits": 35000,
    "cache_hit_rate": 0.78,
    "avg_latency_ms": 2.3,
    "p99_latency_ms": 15.0,
    "contract_valid_rate": 0.998,
    "errors": 5
  },
  "cache": {
    "max_size": 10000,
    "current_size": 7500,
    "evictions": 250,
    "ttl_seconds": 1.0,
    "memory_bytes": 45000000
  }
}
```

---

### GET /api/execution/attribution/{trade_id}

**Purpose:** Get PnL attribution for a single settled trade. Decomposes realized PnL into 5 orthogonal factors. Computes on-demand if not cached.

**Path params:** `trade_id` — execution trade ID.

**Response:** `200 OK`, JSON:

```json
{
  "trade_id": "t1",
  "leader_address": "0x1234...",
  "venue": "polymarket",
  "realized_pnl": 5.0,
  "leader_alpha": 3.5,
  "timing_slippage": -0.8,
  "fee_drag": -0.5,
  "regime_mismatch": 0.0,
  "correlation_cost": 2.8,
  "attribution_ts": "2026-03-15T00:00:00Z"
}
```

**Invariant:** `leader_alpha + timing_slippage + fee_drag + regime_mismatch + correlation_cost == realized_pnl` (within 1e-8).

**Errors:**
- `404` — Trade not found.
- `400` — Trade exists but is not yet settled.

---

### GET /api/execution/attribution/leader/{address}

**Purpose:** Aggregated PnL attribution for a leader over a time window.

**Path params:** `address` — leader wallet address.

**Query params:**
- `window_days` (int, default 30, range 1-365) — lookback window.

**Response:** `200 OK`, JSON:

```json
{
  "leader_address": "0x1234...",
  "window_start_ms": 1700000000000,
  "window_end_ms": 1710000000000,
  "n_trades": 15,
  "total_pnl": 42.5,
  "total_alpha": 35.0,
  "total_slippage": -3.2,
  "total_fee_drag": -5.0,
  "total_regime_mismatch": -1.0,
  "total_correlation_cost": 16.7,
  "alpha_pct": 82.35,
  "slippage_pct": -7.53,
  "fee_drag_pct": -11.76,
  "per_trade": []
}
```

**Errors:**
- `404` — No attributions found for leader.

---

### GET /api/execution/attribution/portfolio

**Purpose:** Portfolio-level PnL attribution aggregated across all leaders.

**Query params:**
- `window_days` (int, default 30, range 1-365) — lookback window.

**Response:** `200 OK`, JSON:

```json
{
  "window_start_ms": 0,
  "window_end_ms": 0,
  "n_leaders": 3,
  "n_trades": 45,
  "total_pnl": 120.0,
  "total_alpha": 95.0,
  "total_slippage": -10.0,
  "total_fee_drag": -15.0,
  "total_regime_mismatch": -2.0,
  "total_correlation_cost": 52.0,
  "per_leader": [...]
}
```

Returns empty portfolio (n_leaders=0, n_trades=0) if no attributions exist.

---

### GET /api/polymarket/leaders/{address}/reputation

**Purpose:** Get the current reputation score and trend for a leader.

**Path params:** `address` — leader wallet address.

**Response:** `200 OK`, JSON:

```json
{
  "leader_address": "0x1234...",
  "reputation_score": 0.72,
  "grade": "B",
  "n_observations": 15,
  "trend": "rising",
  "trend_slope": 3.5,
  "last_updated": "2026-03-15T10:30:00Z"
}
```

**Grading:** A (≥0.8), B (≥0.6), C (≥0.4), D (≥0.2), F (<0.2).

**Trend:** Classified via OLS slope on recent history: rising (>2.0), stable (-2.0 to 2.0), declining (<-2.0).

**Errors:**
- `404` — Leader not tracked (no reputation data).

---

### GET /api/polymarket/leaders/reputation

**Purpose:** List all tracked leader reputations.

**Query params:**
- `sort_by` (str, default "reputation_score") — sort field. Options: "reputation_score", "trend_slope", "n_observations".
- `limit` (int, default 100) — max results.

**Response:** `200 OK`, JSON array of reputation objects (same shape as single-leader response).

---

### POST /api/polymarket/leaders/{address}/reputation/update

**Purpose:** Force a reputation update for a leader using their latest cached quality score.

**Path params:** `address` — leader wallet address.

**Response:** `200 OK`, JSON reputation object (same shape as GET).

**Side effect:** Also triggered automatically by `POST /api/polymarket/analyze` for each analyzed leader.

**EWMA decay rates (regime-conditional):**
- Calm: α=0.05 (slow decay, stable markets)
- Transition: α=0.10 (medium decay)
- Crisis: α=0.20 (fast decay, rapid adaptation)

**Observation blending:** 50% quality_score + 30% attribution_alpha + 20% execution_win_rate (falls back to quality-only when attribution unavailable).

**Errors:**
- `404` — No cached analysis exists for leader.

---

## Phase 15 — Cross-Venue Portfolio, Discovery, Rebalancing

### POST /api/portfolio/cross-venue/optimize

**Purpose:** Optimize portfolio allocation across multiple registered venues with fee-adjusted edges, venue exposure constraints, and cross-venue correlation modeling.

**Request body:** JSON:
```json
{
  "venue_caches": {
    "polymarket": { "0x1": { "edge_summary": { "mean_edge": 0.015, "n_trades": 50 } } },
    "kalshi": { "0x2": { "edge_summary": { "mean_edge": 0.02, "n_trades": 40 } } }
  },
  "min_quality": 40.0,
  "min_trades": 10,
  "min_leaders": 3,
  "max_venue_pct": 0.60
}
```

**Response:** `200 OK`, JSON:
```json
{
  "weights": { "polymarket:0x1": 0.55, "kalshi:0x2": 0.45 },
  "expected_edge": 0.017,
  "expected_variance": 0.0004,
  "n_leaders": 2,
  "family_exposure": { "venue:polymarket": 0.55, "venue:kalshi": 0.45 },
  "included": [ ... ],
  "excluded": [ ... ]
}
```

**Notes:** Uses SLSQP optimization with Ledoit-Wolf shrinkage covariance. Intra-venue correlation = 0.3, cross-venue correlation = 0.05. Fee rates are venue-specific (Polymarket 2%, Kalshi 7%, Manifold 0%).

---

### GET /api/portfolio/cross-venue/current

**Purpose:** Get the current cross-venue portfolio allocation if one has been computed.

**Response:** `200 OK`, JSON with current allocation or empty weights if none computed.

---

### GET /api/discovery/status

**Purpose:** Get the current status of the leader discovery pipeline.

**Response:** `200 OK`, JSON:
```json
{
  "running": false,
  "last_scan_at": "2026-03-15T00:00:00Z",
  "scan_duration_secs": 12.3,
  "candidates_found": 150,
  "candidates_passing": 42,
  "candidates_flagged": 3,
  "scan_source": "polymarket_leaderboard",
  "error": null
}
```

---

### GET /api/discovery/candidates

**Purpose:** List discovered leader candidates from the most recent scan.

**Query params:**
- `min_quality` (float, optional) — minimum quality score filter (default: 0)

**Response:** `200 OK`, JSON array:
```json
[
  {
    "address": "0xabc",
    "handle": "trader42",
    "venue": "polymarket",
    "quality_score": 78.5,
    "quality_grade": "B",
    "recommendation": "copy",
    "pnl_usd": 15234.56,
    "win_rate": 0.6543,
    "n_trades": 120,
    "discovered_at": "2026-03-15T00:00:00Z",
    "strategy_family": "directional"
  }
]
```

---

### POST /api/discovery/scan

**Purpose:** Trigger a manual discovery scan. Runs the crawler, filters by quality, emits `LEADER_DISCOVERED` events for new candidates, and initializes reputation for qualifying leaders.

**Response:** `200 OK`, JSON with `DiscoveryStatus` (same shape as GET status).

---

### GET /api/rebalancing/status

**Purpose:** Get the current status of the rebalancing reactor.

**Response:** `200 OK`, JSON:
```json
{
  "running": false,
  "enabled": true,
  "auto_execute": false,
  "cooldown_seconds": 300.0,
  "min_weight_shift": 0.05,
  "total_triggered": 12,
  "total_skipped": 3,
  "last_rebalance_time": 1742012345.6
}
```

---

### GET /api/rebalancing/history

**Purpose:** Get recent rebalance decision history from the audit trail.

**Query params:**
- `limit` (int, optional) — max records to return (default: 50)

**Response:** `200 OK`, JSON array:
```json
[
  {
    "record_id": "uuid",
    "trigger": "regime_change",
    "trigger_event_id": "evt-123",
    "timestamp": "2026-03-15T00:00:00Z",
    "executed": false,
    "skipped_reason": "auto_execute disabled",
    "old_weights": { "0x1": 0.5, "0x2": 0.5 },
    "new_weights": { "0x1": 0.6, "0x2": 0.4 },
    "weight_shift": 0.2
  }
]
```

---

### POST /api/rebalancing/configure

**Purpose:** Update reactor configuration at runtime.

**Request body:** JSON (all fields optional):
```json
{
  "cooldown_seconds": 60.0,
  "enabled": true,
  "auto_execute": false,
  "min_weight_shift": 0.05
}
```

**Response:** `200 OK`, JSON with full reactor status (same shape as GET status).

---

## Phase 16 — Backtester, Lifecycle, Portfolio Tracking

### POST /api/rebalancing/start

**Purpose:** Start the rebalancing reactor background thread. Subscribes to EventBus events and begins processing triggers.

**Response:** `200 OK`, JSON with reactor status (same shape as GET status).

---

### POST /api/rebalancing/stop

**Purpose:** Stop the rebalancing reactor background thread.

**Response:** `200 OK`, JSON with reactor status.

---

### POST /api/backtest/copy-trading

**Purpose:** Run a copy-trading portfolio backtest. Replays historical leader trade streams through the discovery → portfolio → rebalancing pipeline in simulation.

**Request body:** JSON:
```json
{
  "leader_streams": [
    {
      "address": "0x1",
      "venue": "polymarket",
      "trades": [{"pnl": 50.0}, {"pnl": -20.0}],
      "quality_score": 75.0,
      "fee_rate": 0.02
    }
  ],
  "starting_equity": 100000.0,
  "rebalance_every_n_trades": 50,
  "min_quality": 40.0,
  "min_trades_per_leader": 10,
  "max_venue_pct": 0.60,
  "fee_adjusted": true,
  "allocation_method": "edge_weighted"
}
```

**Allocation methods:** `equal_weight`, `edge_weighted` (quality × log trades), `quality_weighted`.

**Response:** `200 OK`, JSON:
```json
{
  "equity_curve": [100000.0, 100050.0, ...],
  "metrics": {
    "total_return_pct": 12.5,
    "max_drawdown_pct": 3.2,
    "sharpe_ratio": 1.85,
    "sortino_ratio": 2.4,
    "calmar_ratio": 3.9,
    "win_rate": 0.58,
    "final_equity": 112500.0,
    "n_periods": 200
  },
  "leader_attribution": [
    {
      "address": "0x1",
      "venue": "polymarket",
      "weight": 0.45,
      "pnl_contribution": 0.035,
      "standalone_sharpe": 1.2,
      "factors": {
        "leader_alpha": 0.04,
        "fee_drag": -0.003,
        "timing_slippage": 0.0,
        "correlation_cost": -0.002
      }
    }
  ],
  "rebalance_log": [...],
  "config": {...},
  "n_leaders": 4,
  "n_trades_total": 400,
  "venues_used": ["polymarket", "kalshi"]
}
```

---

### GET /api/portfolio/history

**Purpose:** Get historical portfolio snapshots recorded on each optimize/rebalance.

**Query params:**
- `limit` (int, optional) — max snapshots to return (default: 50, max: 500)

**Response:** `200 OK`, JSON array:
```json
[
  {
    "snapshot_id": "uuid",
    "timestamp": "2026-03-15T00:00:00Z",
    "weights": {"0x1": 0.6, "0x2": 0.4},
    "expected_edge": 0.015,
    "n_leaders": 2,
    "source": "rebalance",
    "rebalance_record_id": "uuid-or-null"
  }
]
```

---

### GET /api/portfolio/performance

**Purpose:** Get aggregated portfolio performance metrics computed from all historical snapshots.

**Response:** `200 OK`, JSON:
```json
{
  "total_snapshots": 25,
  "first_snapshot_at": "2026-03-01T00:00:00Z",
  "last_snapshot_at": "2026-03-15T00:00:00Z",
  "total_rebalances": 8,
  "avg_leaders": 5.2,
  "avg_expected_edge": 0.012,
  "weight_stability": 0.15
}
```

**`weight_stability`:** Mean absolute weight change between consecutive snapshots. Lower = more stable portfolio.

---

### GET /api/research/analyses

**Purpose:** List all registered research analyses from the AnalysisRegistry.

**Response:** `200 OK`, JSON array:
```json
[
  { "name": "win_rate_by_price", "description": "Market calibration: actual win rate vs market price" },
  { "name": "maker_vs_taker_returns", "description": "Maker vs taker excess returns by price" }
]
```

---

### POST /api/research/analyses/{name}/run

**Purpose:** Run a research analysis by name. Returns metadata and row count from the analysis output.

**Response:** `200 OK`, JSON:
```json
{
  "analysis": "win_rate_by_price",
  "status": "completed",
  "rows": 95,
  "metadata": { "brier_score": 0.245, "ece": 0.031 },
  "features_published": { "published": 2, "analysis": "win_rate_by_price" }
}
```

**Error:** `404` if analysis name is not registered. `500` if analysis fails.

---

### GET /api/research/indexers

**Purpose:** List all registered research indexers from the IndexerRegistry.

**Response:** `200 OK`, JSON array:
```json
[
  { "name": "kalshi_trades", "description": "Backfills Kalshi trade history" },
  { "name": "polymarket_fpmm_trades", "description": "Backfills legacy Polymarket FPMM trades" }
]
```

---

### POST /api/research/indexers/{name}/run

**Purpose:** Run a research indexer by name. Long-running; blocks until complete.

**Response:** `200 OK`, JSON:
```json
{ "indexer": "kalshi_trades", "status": "completed" }
```

**Error:** `404` if indexer name is not registered. `500` if indexer fails.

---

### GET /api/research/calibration/{venue}

**Purpose:** Get the calibration curve for a venue. Returns the empirical calibration adjustment at a given price level.

**Query parameters:**
- `price` (float, required): Market price in cents (1-99).
- `blend_weight` (float, optional, default 0.3): Weight for empirical adjustment (0=pure market, 1=pure empirical).

**Response:** `200 OK`, JSON:
```json
{
  "venue": "polymarket",
  "market_price_cents": 50.0,
  "market_probability": 0.5,
  "calibration_available": true,
  "adjusted_probability": 0.525,
  "calibration_bias_pp": 5.0,
  "calibration_stats": { "brier_score": 0.245, "ece": 0.031, "n_price_levels": 19 }
}
```

When no calibration curve is cached: `calibration_available: false`, `adjusted_probability: null`.

**Validation:** `422` if price is not in (0, 100) exclusive.

---

### GET /api/research/features

**Purpose:** List all research-derived feature specs (the mapping from analysis outputs to feature store values).

**Response:** `200 OK`, JSON:
```json
{
  "count": 22,
  "features": [
    { "name": "research.polymarket.brier_score", "description": "...", "analysis": "polymarket_win_rate_by_price", "entity_id": "polymarket", "extractor": "metadata.brier_score" }
  ]
}
```

---

### POST /api/research/features/register

**Purpose:** Register all research-derived features in the feature store. Idempotent.

**Response:** `200 OK`, JSON:
```json
{ "registered": 22, "feature_set": { "name": "research_analysis_v1", "set_id": "..." } }
```

---

### GET /api/research/fee-accuracy

**Purpose:** Compare estimated fees from execution trades with ground-truth on-chain fees decoded from blockchain trades.

**Query parameters:**
- `leader_address` (string, optional): Filter by leader address.

**Response:** `200 OK`, JSON:
```json
{
  "total_trades": 150,
  "matched_trades": 42,
  "match_rate": 0.28,
  "mae_usdc": 0.003,
  "mre_pct": 1.2,
  "total_estimated_fees": 12.45,
  "total_onchain_fees": 12.61
}
```

Returns `{ "error": "no data" }` if no execution trades are available.

---
