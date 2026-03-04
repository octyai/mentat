# Phase 2 readiness (Mentat)

This document summarizes what **Crank** and **Crank Control** can rely on from Mentat when integrating (Phase 2). Mentat does not implement Crank repo work; this is the contract and surface Mentat exposes.

---

## API surface

- **Base URL:** Configurable via `MENTAT_HOST` / `MENTAT_PORT` or `mentat serve --host / --port`. Crank Control sets `NEXT_PUBLIC_MENTAT_API_URL` to this base.

| Endpoint | Purpose |
|----------|--------|
| `GET /api` | Discovery: service, version, links (health, docs, openapi) |
| `GET /api/ml` | ML discovery: service, version, links under `/api/ml` (health, models, backtest) |
| `GET /api/health` | Connectivity and version check |
| `GET /api/ml/health` | Alias for health; use base path `/api/ml` for all ML endpoints |
| `GET /api/metrics` | Uptime, request counts, latency (observability) |
| `GET /api/models` | List model bundles in registry |
| `GET /api/ml/models` | Alias for list; use base path `/api/ml` for ML operations |
| `GET /api/models/{name}` | Single model metadata (same shape as list entry) |
| `GET /api/ml/models/{id}` | Alias for single model |
| `POST /api/models/upload` | Upload ZIP bundle (ONNX + feature_config + short_doc) |
| `POST /api/ml/models` | Same as upload; for Crank Control “Upload model” (ZIP) |
| `GET /api/models/{name}/contract` | Per-model feature contract (name, type, expected range) for Feature contract table |
| `GET /api/ml/models/{id}/contract` | Alias for contract; Crank Control can use `GET /api/ml/models/:id/contract` |
| `GET /api/ml/models/{id}/feature_stats` | Alias for feature_stats (baseline for drift) |
| `POST /api/ml/models/{id}/drift` | Alias for drift comparison |
| `GET /api/models/{name}/feature_stats` | Train-set feature stats (baseline for drift) |
| `POST /api/models/{name}/drift` | Compare current stats to baseline; drift score |
| `POST /api/backtest` | Run backtest (server-local Parquet + ONNX + feature config) |
| `POST /api/ml/backtest` | Alias for backtest; Backtest Lab can use `/api/ml` base |
| `DELETE /api/models/{name}` | Remove model and artifacts from registry |
| `DELETE /api/ml/models/{id}` | Alias for delete model |
| `POST /api/polymarket/portfolio/optimize` | Multi-leader portfolio optimization (SLSQP) |
| `GET /api/polymarket/portfolio/current` | Last optimized portfolio allocation |
| `GET /api/polymarket/monitors` | List monitored leaders with status |
| `POST /api/polymarket/monitors/{address}/configure` | Set per-leader monitoring thresholds |
| `GET /api/polymarket/alerts` | List monitoring alerts (filterable by address/since) |
| `POST /api/polymarket/monitors/{address}/check` | Manually trigger monitor check |

- **OpenAPI:** `GET /openapi.json`, `GET /docs` (Swagger UI) when server is running.
- **Contract:** [API_CONTRACT.md](API_CONTRACT.md) is the canonical HTTP contract for Crank Control.

---

## Environment (server)

| Variable | Purpose |
|----------|--------|
| `MENTAT_MODELS_DIR` | Directory for model bundles (default: `models`) |
| `MENTAT_BASE_DIR` | Optional root for backtest paths (paths must stay under it) |
| `MENTAT_CORS_ORIGINS` | Comma-separated origins for CORS (default: `http://localhost:3000`) |
| `MENTAT_MAX_UPLOAD_BYTES` | Max upload body size in bytes (default: 50 MiB); `413` when exceeded; `0` = no limit |

---

## Artifacts (per model)

- **Required:** `{name}.onnx`, `{name}_feature_config.json`, `{name}_short_doc.md`.
- **Optional:** `{name}_feature_stats.json`, `{name}_data_manifest.json`, `{name}_manifest.json` (version), `{name}_feature_importance.json`, etc.

Data contracts (Parquet schema, feature vector, ONNX I/O) are in [DATA_CONTRACTS.md](DATA_CONTRACTS.md). Crank’s FeaturePipe and inference must match the feature config and short doc.

---

## CLI (research / ops)

- `mentat run` — Full pipeline (load → features → label → train → backtest → export).
- `mentat run-backtest-only` — Backtest from existing ONNX + feature config + Parquet.
- `mentat list-models` — List models in `MENTAT_MODELS_DIR`.
- `mentat validate-bundle` — Validate a ZIP or directory (ONNX + config + one inference).
- `mentat bundle` — Create ZIP from output dir.
- `mentat serve` — Start HTTP API (uvicorn).

---

## See also

- [CRANK_CONTROL_INTEGRATION.md](CRANK_CONTROL_INTEGRATION.md) — Short guide to connect Crank Control to Mentat (env, ML page, Backtest Lab).
- [ROADMAP.md](../ROADMAP.md) — Phase 2 prep (Mentat) and Phase 2 (Crank repo).
- [CRANK_INTEGRATION.md](CRANK_INTEGRATION.md) — Data contracts and producing artifacts for Crank.
