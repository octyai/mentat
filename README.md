# Mentat

**Mentat** is the Research Application for the [Crank](https://github.com/madmansn0w/crank) crypto trading framework. Named after the human "computers" in Frank Herbert's *Dune*, it handles data ingestion, feature engineering, model training, validation, backtesting, and model export. Crank consumes Mentat’s artifacts (ONNX models + feature config) for low-latency inference in the live trading loop.

Mentat does **not** run in production next to Crank; it is used offline to discover and validate signals, then export models and contracts so Crank can run them in real time.

---

## Relationship to Crank

- **Crank** (Rust): Live trading — WebSocket market data → OrderBook → (optional) FeaturePipe + ONNX inference → Strategies → TradeEngine → exchange. Backtesting uses the same Parquet snapshot schema.
- **Mentat** (Python): Research — load Parquet (same schema as Crank) → feature engineering → train/validate → backtest ML strategy → export ONNX + feature config. Crank’s FeaturePipe and inference layer are implemented to match Mentat’s feature schema and model contract.

See [docs/CRANK_INTEGRATION.md](docs/CRANK_INTEGRATION.md) for data contracts (snapshot schema, feature vector, model I/O) and [ROADMAP.md](ROADMAP.md) for the implementation checklist.

---

## Crank Control / TCI

**Crank Control** is the Trading Command Interface (TCI) for Crank and Mentat — a separate UI repo that consumes Crank’s HTTP API and, when available, Mentat’s HTTP APIs.

Mentat exposes HTTP APIs consumed by Crank Control:

1. **Backtest API** — Submit backtest jobs, retrieve results (e.g. Sharpe, Sortino, equity curve). Powers the Backtest Lab in the UI.
2. **Mentat ML service** — Model registry, upload ONNX + feature config, drift. Set `NEXT_PUBLIC_MENTAT_API_URL` in `.env` to connect; when configured, the ML page will show the registry, upload flow, and drift graph.

These APIs are the HTTP surface for the TCI; they do **not** change the existing Crank–Mentat artifact contract (ONNX, feature config). Data contracts remain as in `docs/CRANK_INTEGRATION.md`.

- **Crank Control repo:** Same org as Crank (e.g. `crank-control`); see Crank’s docs/roadmap for the TCI plan and phasing.

**Serving the API:** Run `mentat serve` (default: `http://0.0.0.0:8000`). Set `MENTAT_HOST` / `MENTAT_PORT` or use `mentat serve --host 0.0.0.0 --port 8000`. In Crank Control’s `.env`, set **`NEXT_PUBLIC_MENTAT_API_URL`** to the Mentat base URL (e.g. `http://localhost:8000`) to connect to the Mentat Backtest API. Until that is set, run backtests via the Mentat or Crank CLI; when configured, the Backtest Lab page will list jobs, support parameter search, run new backtests, and show results (Sharpe/Sortino, equity curve, Monte Carlo). The same URL connects the **Mentat ML service** page (model registry, upload ONNX + feature config, drift); when configured, that page will show the registry, upload flow, and drift graph. To start Mentat together with Crank and Crank Control via Crank’s `run-all.sh`, set `export MENTAT_CMD=mentat serve` (or `mentat serve --port 8000`) before running the script. **Quick start:** [Connecting Crank Control to Mentat](docs/CRANK_CONTROL_INTEGRATION.md). **Full API contract:** [docs/API_CONTRACT.md](docs/API_CONTRACT.md).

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

- `data/` — Parquet datasets (gitignored by default; add sample or schema docs).
- `models/` — Exported ONNX models and feature configs (gitignored; document naming).
- `notebooks/` — Jupyter notebooks for exploration and experiments.
- `src/` — Python package: data loaders, feature pipeline, training, backtest, export.
- `docs/` — Data contracts, Crank integration, and references.

---

## Setup

```bash
python -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
pip install -e ".[dev]"    # optional: for tests and examples
```

Place Parquet files (from Crank’s pipeline or Binance-style exports) in `data/` or set paths in config/notebooks.

---

## Usage

**Pipeline (CLI):** `mentat --data path/to/snapshots.parquet --output models --model-name my_model`. Use `--model-type regressor` to train on forward return. See `examples/README.md` and `mentat --help` for options. **API (Crank Control):** `mentat serve` — serves GET `/api/health`, GET `/api/models`, POST `/api/backtest`. **Validate export:** `python examples/validate_export.py --onnx ... --feature-config ...` **Tests:** `pytest tests/`

- **Data:** Shared snapshot schema in `docs/DATA_CONTRACTS.md`.
- **Features:** `src/mentat/features/`; feature config (names, order, normalization) exported for Crank.
- **Train:** Classifier (direction label) or regressor (forward return); pipeline handles split, backtest, export.
- **Backtest:** Same metrics as Crank BacktestResult (PnL, Sharpe, Sortino, drawdown).
- **Export:** ONNX + feature config + short doc to output_dir; thresholds and labeling rule documented for Crank.

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the phased checklist aligned with Crank’s Phase 2 — ML/Quant Research & Inference.

---

## License

Same as Crank (see Crank repo for license details). This project is part of the same hybrid ML/quant system.
