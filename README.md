# Mentat

**Mentat** is the ML research and production service for the [Crank](https://github.com/madmansn0w/crank) crypto trading framework. Named after the human "computers" in Frank Herbert’s *Dune*, it handles data ingestion, feature engineering, model training, validation, backtesting, model export, and production serving. Crank consumes Mentat’s artifacts (ONNX models + feature config) for low-latency inference in the live trading loop, and calls Mentat’s APIs at runtime for Kelly sizing, CVaR risk limits, drift detection, and governance.

Mentat runs as a production HTTP service alongside Crank, providing 158 API endpoints for model management, backtesting, feature serving, observability, and governance. It ships with Kubernetes manifests, a Helm chart, Prometheus metrics, and a structured alerting pipeline.

---

## Relationship to Crank

- **Crank** (Rust): Live trading — WebSocket market data → OrderBook → (optional) FeaturePipe + ONNX inference → Strategies → TradeEngine → exchange. Backtesting uses the same Parquet snapshot schema.
- **Mentat** (Python): Research — load Parquet (same schema as Crank) → feature engineering → train/validate → backtest ML strategy → export ONNX + feature config. Crank’s FeaturePipe and inference layer are implemented to match Mentat’s feature schema and model contract.

See [docs/CRANK_INTEGRATION.md](docs/CRANK_INTEGRATION.md) for data contracts (snapshot schema, feature vector, model I/O) and [ROADMAP.md](ROADMAP.md) for the implementation checklist.

---

## Crank Control / TCI

**Crank Control** is the Trading Command Interface (TCI) — a Next.js dashboard that consumes both Crank and Mentat APIs. Mentat provides APIs for:

- **Model management** — Registry, upload, drift detection, A/B testing, promotion
- **Backtesting** — Standard, walk-forward, regime-aware sizing, portfolio-level
- **Quantitative tools** — Kelly sizing, CVaR/tail risk, execution algorithms
- **Governance** — Audit log, lineage, model cards, promotion decisions
- **Feature serving** — Feature store, streaming computation, point-in-time retrieval
- **Observability** — Prometheus metrics, structured alerting, event streaming (SSE)

**Serving:** `mentat serve` (default: `http://0.0.0.0:8000`). Set `MENTAT_HOST`/`MENTAT_PORT` or use CLI flags. In Crank Control’s `.env`, set `NEXT_PUBLIC_MENTAT_API_URL=http://localhost:8000`.

**Quick start:** [Connecting Crank Control to Mentat](docs/CRANK_CONTROL_INTEGRATION.md). **Full API contract:** [docs/API_CONTRACT.md](docs/API_CONTRACT.md).

---

## Scope

1. **Data ingestion** — Parquet order-book snapshots with columns: `timestamp` (UInt64), `bid_prices`, `bid_qtys`, `ask_prices`, `ask_qtys` (lists of float). Same schema as Crank’s `BacktestEngine::load_data`.
2. **Feature engineering** — Build a feature vector from snapshots (and optional history). Document names, order, formulas, and window lengths so Crank’s FeaturePipe can mirror them.
3. **Training & validation** — Train classifiers/regressors with proper train/val/test splits and a documented labeling rule (e.g. forward return over N steps).
4. **Backtesting** — Simulate the ML strategy (features → model → signal → PnL). Report same metrics as Crank: PnL, Sharpe, Sortino, max drawdown, win rate.
5. **Model export** — Export to ONNX; document input shape, output shape, and preprocessing so Crank’s inference layer matches.
6. **Artifacts for Crank** — `.onnx` model file, feature config (names, order, normalization), and a short doc (labeling rule, thresholds for converting score to signals).

---

## Repository layout

- `data/` — Parquet datasets (gitignored).
- `models/` — Exported ONNX models and feature configs (gitignored).
- `notebooks/` — Jupyter notebooks for exploration and experiments.
- `src/mentat/` — Python package:
  - `api/` — FastAPI application (158 endpoints), SSE streaming, event bus, Dragonfly bridge, Prometheus metrics
  - `features/` — Feature engineering pipeline + temporal features
  - `feature_store/` — Feature registry, retrieval, serving, streaming, caching (10 modules)
  - `training/` — Model training: ensemble, temporal attention, online learning, diversity metrics
  - `backtest/` — Backtesting: standard, walk-forward, regime-aware sizing, portfolio-level, attribution
  - `export/` — ONNX export for classifiers, ensembles, attention models
  - `governance/` — Audit log, lineage, model cards, promotion decisions, event bridge
  - `execution/` — Drift detection, retraining executor
  - `alerting/` — Structured alerting pipeline with rules engine
  - `migrations/` — Database migration framework
- `deploy/` — Kubernetes manifests (`k8s/`) and Helm chart (`helm/mentat/`)
- `docs/` — Data contracts, API contract, Crank integration guides.

---

## Setup

```bash
# Using uv (recommended)
uv sync
uv sync --extra dev       # for tests

# Or using pip
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Optional extras: `pip install -e ".[dragonfly]"` for DragonflyDB/Redis pub/sub support.

Place Parquet files (from Crank’s pipeline or Binance-style exports) in `data/` or set paths in config/notebooks.

---

## Usage

```bash
# Train a model
mentat --data path/to/snapshots.parquet --output models --model-name my_model

# Serve the API
mentat serve                          # http://0.0.0.0:8000
mentat serve --host 0.0.0.0 --port 9000

# Validate an export
python examples/validate_export.py --onnx model.onnx --feature-config config.json

# Run tests
uv run pytest tests/ -x -q            # 1138 tests

# Type checking
uv run mypy src/mentat/api/           # strict, 0 errors
```

**Docker:**
```bash
docker build -t mentat .
docker run -p 8000:8000 mentat
```

See `mentat --help` for all CLI options, [docs/API_CONTRACT.md](docs/API_CONTRACT.md) for the full endpoint reference.

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the phased checklist aligned with Crank’s Phase 2 — ML/Quant Research & Inference.

---

## License

Same as Crank (see Crank repo for license details). This project is part of the same hybrid ML/quant system.
