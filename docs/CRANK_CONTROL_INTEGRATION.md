# Connecting Crank Control to Mentat

Short guide to point **Crank Control** (TCI) at the Mentat ML API for the ML page and Backtest Lab.

---

## 1. Start Mentat

```bash
mentat serve
```

- Listens on `http://0.0.0.0:8000` by default.
- Override with `MENTAT_HOST` / `MENTAT_PORT` or `mentat serve --host / --port`.
- Optional: copy `examples/mentat-serve.env` to `.env` and uncomment vars; `mentat serve` loads `.env` automatically.

---

## 2. Configure Crank Control

In Crank Control’s `.env` set:

```bash
NEXT_PUBLIC_MENTAT_API_URL=http://localhost:8000
```

Use your Mentat base URL (no trailing slash). The ML page and Backtest Lab use this for all Mentat requests.

---

## 3. Optional server env (Mentat)

| Variable | Purpose |
|----------|--------|
| `MENTAT_MODELS_DIR` | Model registry directory (default: `models`) |
| `MENTAT_BASE_DIR` | Root for backtest paths (paths must stay under it) |
| `MENTAT_CORS_ORIGINS` | Comma-separated origins (default: `http://localhost:3000`) |
| `MENTAT_HOST` / `MENTAT_PORT` | Bind host and port (default: `0.0.0.0`, `8000`) |
| `MENTAT_MAX_UPLOAD_BYTES` | Max upload size in bytes (default: 50 MiB); `0` = no limit |

See `examples/mentat-serve.env` for all options.

---

## 4. What works once connected

- **ML page:** List models (`GET /api/ml/models`), get one, upload ZIP bundle (`POST /api/ml/models`), feature contract, drift (feature_stats + drift), delete. Use base path `/api/ml` for all ML operations.
- **Backtest Lab:** Run backtest via `POST /api/ml/backtest` (or `POST /api/backtest`). Request body: `data_path`, `onnx_path`, `feature_config_path`, optional `include_equity_curve`. Paths are **server-local** (relative to Mentat’s cwd or `MENTAT_BASE_DIR`).
- **Discovery:** `GET /api` and `GET /api/ml` return service name, version, and links (e.g. health, models, backtest under `/api/ml`). `GET /openapi.json`, `GET /docs` (Swagger UI) on the same base URL.

---

## See also

- [API_CONTRACT.md](API_CONTRACT.md) — Full HTTP contract (request/response shapes, query params, errors).
- [PHASE2_READINESS.md](PHASE2_READINESS.md) — Endpoints, env, artifacts, CLI summary.
