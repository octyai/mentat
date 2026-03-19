# Getting Started with Mentat

Step-by-step guide to installing, configuring, and using Mentat — from first run through production deployment with Crank.

---

## 1. Install

```bash
git clone <your-mentat-repo> && cd mentat

# Core install (training, backtest, API, all analytics)
uv sync

# Development (adds pytest, linting)
uv sync --extra dev

# DragonflyDB pub/sub bridge to Crank (optional)
uv sync --extra dragonfly

# Research module — indexers, analyses, calibration bridge (optional)
uv sync --extra research-all
```

Verify:

```bash
mentat --help          # CLI works
pytest tests/ -x -q    # tests pass
```

---

## 2. Train Your First Model

Mentat's core workflow: load Parquet snapshots → compute features → label → train/val/test split → train → backtest → export ONNX.

### From the CLI

```bash
# Minimal: train a classifier on your Parquet data
mentat --data data/snapshots.parquet --output models --model-name my_model

# Regressor (predict forward return instead of direction)
mentat --data data/snapshots.parquet --output models --model-name my_reg --model-type regressor

# With quality gates: refuse export if backtest underperforms
mentat --data data/snapshots.parquet --output models --model-name gated \
  --min-sharpe 0.5 --max-drawdown-pct 20

# Walk-forward cross-validation (5 folds)
mentat --data data/snapshots.parquet --output models --model-name wf --cv-folds 5

# From a TOML config (see examples/pipeline_config.toml)
mentat --config examples/pipeline_config.toml
```

### From Python

```python
from mentat.pipeline import run_pipeline, PipelineConfig

result = run_pipeline(PipelineConfig(
    data_path="data/snapshots.parquet",
    output_dir="models",
    model_name="my_model",
    min_sharpe_for_export=0.5,
))
print(result.backtest_result.sharpe_ratio)
```

### What gets exported

```
models/
  my_model.onnx                    # ONNX model (Crank loads this)
  my_model_feature_config.json     # Feature names, order, normalization
  my_model_short_doc.md            # Training summary, metrics, thresholds
```

### Validate the bundle

```bash
mentat validate-bundle --model-name my_model --output-dir models
# or manually:
python examples/validate_export.py --onnx models/my_model.onnx \
  --feature-config models/my_model_feature_config.json
```

---

## 3. Run a Backtest Without Training

If you already have an ONNX model and feature config (from a previous run or another source):

```bash
mentat run-backtest-only \
  --data data/snapshots.parquet \
  --onnx models/my_model.onnx \
  --feature-config models/my_model_feature_config.json \
  --output metrics.json \
  --output-equity-curve equity.json
```

---

## 4. Hyperparameter Search

Grid or random search over pipeline parameters, ranked by Sharpe ratio (default):

```bash
# Grid search: 6 trials (C × forward_n_steps)
mentat tune --config examples/pipeline_config.toml \
  --grid C=0.1,1,10 --grid forward_n_steps=1,2

# Random search: sample 10 from a larger grid
mentat tune --config examples/pipeline_config.toml \
  --grid C=0.01,0.1,1,10 --grid alpha=0.1,1,10 \
  --random 10 --metric sharpe_ratio
```

Best model is copied to the output dir. `tune_report.json` has all trial results.

---

## 5. Start the API Server

```bash
mentat serve                          # http://0.0.0.0:8000
mentat serve --host 0.0.0.0 --port 9000

# Open Swagger UI
open http://localhost:8000/docs
```

### Environment variables

Create a `.env` in the project root (loaded automatically) or export in your shell:

| Variable | Default | Purpose |
|----------|---------|---------|
| `MENTAT_HOST` | `0.0.0.0` | Bind address |
| `MENTAT_PORT` | `8000` | Bind port |
| `MENTAT_MODELS_DIR` | `models` | Model registry directory |
| `MENTAT_BASE_DIR` | cwd | Root for data paths |
| `MENTAT_CORS_ORIGINS` | `http://localhost:3000` | Allowed CORS origins |
| `MENTAT_AUTO_SCHEDULER` | `1` | Auto-start background scheduler |
| `MENTAT_AUTO_REACTOR` | `1` | Auto-start rebalancing reactor |
| `MENTAT_LOG_LEVEL` | `INFO` | Logging level |
| `MENTAT_JSON_LOGS` | `0` | JSON structured logging |
| `DATABASE_URL` | — (required) | PostgreSQL connection (`postgresql://user:pass@host:5432/db`) |
| `DRAGONFLY_URL` | — | DragonflyDB connection (enables Crank bridge) |

See `examples/mentat-serve.env` for all options.

### What starts automatically

When the server boots, these background systems initialize:

| System | What it does |
|--------|-------------|
| **Event bus** | In-process pub/sub for all 39 event types |
| **Scheduler** (7 jobs) | Heartbeat (30s), leader drift check (5m), execution drift (10m), retraining poll (2m), discovery scan (1h), retention purge (24h), research backfill (24h, disabled by default) |
| **Rebalancing reactor** | Listens for regime changes, drift alerts, wallet intel → recomputes portfolio weights |
| **DragonflyDB bridge** | Dual-writes events to Crank channels (requires `DRAGONFLY_URL`) |
| **DragonflyDB subscriber** | Ingests Crank events: order fills, settlements, regime changes, risk updates (requires `DRAGONFLY_URL`) |

---

## 6. Connect to Crank

Crank consumes Mentat through three channels:

### A. ONNX Artifacts

Copy your exported model to Crank's config:

```toml
# crank config.toml
[ml]
model_path = "models/my_model.onnx"
inference_enabled = true
feature_config_path = "models/my_model_feature_config.json"
```

Crank loads the ONNX model at startup and runs inference on every book update.

### B. REST API

Set `MENTAT_API_URL` in Crank's `.env`:

```bash
MENTAT_API_URL=http://localhost:8000
```

Crank uses this to:
- POST execution trades (`/api/execution/trades`) — Mentat stores them for drift detection
- GET Kelly sizing (`/api/kelly/sizing`) — optimal position fractions
- GET CVaR limits (`/api/analytics/cvar`) — tail risk bounds
- POST retraining requests when drift is detected
- PATCH trade settlements

### C. SSE Events

Enable in Crank's `config.toml`:

```toml
[ml]
mentat_sse_enabled = true
```

Crank subscribes to `GET /api/events/stream` for real-time events: drift alerts, retraining status, promotion decisions, heartbeats. The TUI shows connection status.

### D. DragonflyDB (bidirectional)

When both Crank and Mentat have `DRAGONFLY_URL` set, events flow both ways:
- **Crank → Mentat:** Order fills, settlements, regime changes, risk updates, wallet intel, market discovery (7 channels)
- **Mentat → Crank:** Mentat events dual-written to `mentat_events` channel

---

## 7. Connect to Crank-Control

In Crank-Control's `.env`:

```bash
NEXT_PUBLIC_MENTAT_API_URL=http://localhost:8000
```

This enables:
- **ML page:** Model registry, upload, feature contracts, drift comparison
- **Backtest Lab:** Run/compare backtests, parameter search, equity curves, Monte Carlo
- **Analytics:** Kelly sizing, CVaR, strategy drift, execution algorithms
- **Events:** Real-time SSE streaming for notifications

---

## 8. Leader Discovery & Copy Trading

### Run the crawler

```bash
# CLI (one-shot scan)
mentat crawl
mentat crawl --dry-run                    # scan without publishing to Dragonfly
mentat crawl --max-candidates 50
mentat crawl --categories CRYPTO,OVERALL

# Via API (when server is running)
curl -X POST http://localhost:8000/api/discovery/scan
```

The discovery pipeline: scrape Polymarket leaderboard → fetch trade history → compute edge/quality/red-flags → score and rank → publish to Dragonfly (Crank's crawler consumer picks them up).

### Auto-discovery

The scheduler runs `discovery_scan` every hour by default. Override:

```bash
MENTAT_SCHED_DISCOVERY_SCAN_SECONDS=1800  # every 30 min
```

### Portfolio optimization

```bash
# Optimize weights across leaders
curl -X POST http://localhost:8000/api/polymarket/portfolio/optimize \
  -H "Content-Type: application/json" \
  -d '{"leader_addresses": ["0xabc...", "0xdef..."]}'
```

The rebalancing reactor automatically reoptimizes when it receives regime change or drift events.

---

## 9. Research Module

Requires the `research-all` extra. Provides 5 indexers and 22 analyses for Kalshi and Polymarket.

### Run indexers

```bash
# Via API
curl -X POST http://localhost:8000/api/research/indexers/polymarket_trades/run
curl -X POST http://localhost:8000/api/research/indexers/kalshi_markets/run

# Available indexers: kalshi_trades, kalshi_markets,
#   polymarket_trades, polymarket_markets, polymarket_blockchain
```

### Run analyses

```bash
curl -X POST http://localhost:8000/api/research/analyses/run \
  -H "Content-Type: application/json" \
  -d '{"analysis_name": "polymarket_market_microstructure"}'
```

### Feature bridge

Research-derived features auto-publish to the feature store:

```bash
# List available research feature specs
curl http://localhost:8000/api/research/features/specs

# Get latest features for an entity
curl http://localhost:8000/api/features/latest/polymarket
```

### Calibration bridge

Blends empirical win-rate curves into fair value estimation:

```bash
curl http://localhost:8000/api/research/calibration/curve?venue=polymarket
```

---

## 10. Analytics Endpoints

### Kelly Criterion

```bash
# Binary Kelly
curl -X POST http://localhost:8000/api/kelly/sizing \
  -H "Content-Type: application/json" \
  -d '{"win_prob": 0.6, "win_return": 1.0, "loss_return": 1.0}'

# Trade-based Kelly (from actual trade PnLs)
curl -X POST http://localhost:8000/api/kelly/from-trades \
  -H "Content-Type: application/json" \
  -d '{"trade_pnls": [0.05, -0.03, 0.08, -0.02, 0.04]}'
```

### CVaR / Tail Risk

```bash
curl -X POST http://localhost:8000/api/analytics/cvar \
  -H "Content-Type: application/json" \
  -d '{"returns": [-0.05, -0.02, 0.01, -0.08, 0.03], "confidence": 0.95}'
```

### Strategy Drift

```bash
curl -X POST http://localhost:8000/api/models/my_model/drift \
  -H "Content-Type: application/json" \
  -d '{"current_stats": {"imbalance": {"mean": 0.02, "std": 0.15}}}'
```

### Execution Algorithms

```bash
curl -X POST http://localhost:8000/api/analytics/execution/compare \
  -H "Content-Type: application/json" \
  -d '{"total_quantity": 100, "duration_seconds": 3600, "volatility": 0.02}'
```

---

## 11. Governance & Audit

Every significant action is logged to an immutable audit trail:

```bash
# Query audit log
curl "http://localhost:8000/api/governance/audit-log?limit=20"

# Filter by entity
curl "http://localhost:8000/api/governance/audit-log?entity_id=my_model"

# Model lineage (parent chain)
curl http://localhost:8000/api/governance/lineage/my_model

# Model card
curl http://localhost:8000/api/governance/model-cards/my_model
```

---

## 12. SSE Event Streaming

Subscribe to real-time events:

```bash
# All events
curl -N http://localhost:8000/api/events/stream

# Filter by type
curl -N "http://localhost:8000/api/events/stream?types=drift.alert,retrain.completed"

# Event history (ring buffer replay)
curl "http://localhost:8000/api/events/history?limit=10"

# List all event types
curl http://localhost:8000/api/events/types
```

39 event types spanning: trades, drift, retraining, promotion, scheduler, snapshots, model export, online learning, features, copy trading, research, and system heartbeat.

---

## 13. CLI Reference

| Command | Purpose |
|---------|---------|
| `mentat --data ... --output ...` | Full pipeline: train + backtest + export |
| `mentat --config path.toml` | Pipeline from TOML config |
| `mentat serve` | Start HTTP API server |
| `mentat tune --config ... --grid ...` | Hyperparameter search |
| `mentat run-backtest-only` | Backtest from existing ONNX |
| `mentat list-models` | List exported model bundles |
| `mentat validate-bundle` | Validate ONNX + feature config + short doc |
| `mentat bundle` | Package model into directory or ZIP |
| `mentat validate-artifact` | Validate any artifact bundle |
| `mentat crawl` | Run leader discovery crawler |
| `mentat run-convexity` | Convexity validation bundle |
| `mentat run-ruin` | Risk-of-ruin simulation bundle |
| `mentat run-feature-importance` | Feature importance analysis bundle |
| `mentat run-regime` | Regime analytics bundle |
| `mentat run-vol-transition` | Vol transition forecast bundle |
| `mentat run-cross-venue` | Cross-venue evaluation bundle |
| `mentat run-strategy-artifact` | Full inference → rules → strategy artifact |
| `mentat run-polymarket-edge` | Polymarket fair value + edge analysis |
| `mentat run-inference` | Strategy inference hypothesis suite |
| `mentat evaluate-regimes` | Regime evaluation harness |

Every command supports `--help` for full options.

---

## 14. Deployment

### Docker

```bash
docker build -t mentat .
docker run -p 8000:8000 -v ./models:/app/models mentat serve
```

### Kubernetes / Helm

```bash
# Raw manifests
kubectl apply -f deploy/k8s/

# Helm chart (HPA, PDB, ServiceMonitor for Prometheus)
helm install mentat deploy/helm/mentat/
```

### Production checklist

- [ ] Set `MENTAT_JSON_LOGS=1` for structured logging
- [ ] Set `MENTAT_CORS_ORIGINS` to your actual frontend origins
- [ ] Set `DRAGONFLY_URL` for Crank event bridge
- [ ] Set `DATABASE_URL` to your PostgreSQL + TimescaleDB connection string
- [ ] Mount persistent volume for `models/`
- [ ] Configure Prometheus scraping at `/metrics/prometheus`
- [ ] Review scheduler intervals for your workload

---

## Further Reading

| Document | Contents |
|----------|----------|
| [API_CONTRACT.md](API_CONTRACT.md) | All 185 endpoints with request/response schemas |
| [DATA_CONTRACTS.md](DATA_CONTRACTS.md) | Parquet snapshot schema, feature vector contract |
| [CRANK_INTEGRATION.md](CRANK_INTEGRATION.md) | ONNX contract, feature config, backtest parity |
| [CRANK_CONTROL_INTEGRATION.md](CRANK_CONTROL_INTEGRATION.md) | Quick setup for Crank-Control |
| [PARITY_TESTING.md](PARITY_TESTING.md) | Backtest parity between Mentat and Crank |
| [LOGGING.md](LOGGING.md) | Logging configuration |
| Swagger UI | `http://localhost:8000/docs` |
| OpenAPI JSON | `http://localhost:8000/openapi.json` |
