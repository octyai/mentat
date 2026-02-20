# Mentat HTTP API contract (Crank Control)

This document describes the HTTP API exposed by `mentat serve` for consumption by **Crank Control** (TCI). Base URL is configurable; default is `http://0.0.0.0:8000` (set `MENTAT_HOST` / `MENTAT_PORT` or use `mentat serve --host / --port`).

---

## Crank Control setup

Set **`NEXT_PUBLIC_MENTAT_API_URL`** in Crank Control’s `.env` to the Mentat server base URL (e.g. `http://localhost:8000`).

- **Backtest API:** That URL connects to the Mentat Backtest API. Until set, run backtests via the Mentat or Crank CLI. When configured, the Backtest Lab page will list jobs, support parameter search, run new backtests, and show results (Sharpe/Sortino, equity curve, Monte Carlo).
- **Mentat ML service:** The same URL connects to the Mentat ML API (model registry, upload ONNX + feature config, drift). When configured, the ML page will show the registry, upload flow, and drift graph.

---

## Endpoints

### GET /api/health

**Purpose:** Connectivity and version check for Crank Control.

**Response:** `200 OK`, JSON body:

```json
{
  "status": "ok",
  "version": "0.1.0"
}
```

- `version`: Mentat package version (from package metadata or fallback).

---

### GET /api/models

**Purpose:** List exported model bundles (ONNX + feature config + short doc) in the server’s models directory.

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

**Errors:** `400` with `{"detail": "..."}` for non-ZIP upload, invalid ZIP, missing required files, or validation failure.

---

### POST /api/backtest

**Purpose:** Run a backtest from ONNX + feature config on server-local Parquet data. Used by Backtest Lab in Crank Control.

**Request body:** JSON:

```json
{
  "data_path": "path/to/snapshots.parquet",
  "onnx_path": "path/to/model.onnx",
  "feature_config_path": "path/to/model_feature_config.json",
  "include_equity_curve": false
}
```

- Paths are **server-local**. If `MENTAT_BASE_DIR` is set, paths are resolved relative to it and must not escape it.
- `include_equity_curve`: If `true`, response includes `equity_curve` and `trade_pnls` (arrays of floats).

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
  "trade_pnls": [...]
}
```

`equity_curve` and `trade_pnls` are omitted when `include_equity_curve` is `false`.

**Errors:** `400` with `{"detail": "..."}` for missing files, invalid paths, or backtest failures.

---

## CORS and environment

- **CORS:** Allowed origins are set via `MENTAT_CORS_ORIGINS` (comma-separated; default: `http://localhost:3000`). Credentials and usual methods/headers are allowed so the browser can call the API from Crank Control.
- **Base URL in Crank Control:** Set `NEXT_PUBLIC_MENTAT_API_URL` (e.g. `http://localhost:8000`) in Crank Control’s `.env` so the UI targets the Mentat server.

No change to the existing Crank–Mentat **data** contracts (Parquet schema, feature vector, ONNX I/O) is implied by this API.
