# Mentat

[![Repository](https://img.shields.io/badge/github-madmansn0w%2Fmentat-blue)](https://github.com/madmansn0w/mentat)

**Mentat** is the Research Application for the [Crank](https://github.com/madmansn0w/crank) crypto trading framework. Named after the human "computers" in Frank Herbert's *Dune*, it handles data ingestion, feature engineering, model training, validation, backtesting, and model export. Crank consumes Mentat’s artifacts (ONNX models + feature config) for low-latency inference in the live trading loop.

Mentat does **not** run in production next to Crank; it is used offline to discover and validate signals, then export models and contracts so Crank can run them in real time.

---

## Relationship to Crank

- **Crank** (Rust): Live trading — WebSocket market data → OrderBook → (optional) FeaturePipe + ONNX inference → Strategies → TradeEngine → exchange. Backtesting uses the same Parquet snapshot schema.
- **Mentat** (Python): Research — load Parquet (same schema as Crank) → feature engineering → train/validate → backtest ML strategy → export ONNX + feature config. Crank’s FeaturePipe and inference layer are implemented to match Mentat’s feature schema and model contract.

See [docs/CRANK_INTEGRATION.md](docs/CRANK_INTEGRATION.md) for data contracts (snapshot schema, feature vector, model I/O) and [ROADMAP.md](ROADMAP.md) for the implementation checklist.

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
- `src/mentat/` — Python package: `loaders`, `features`, `labeling`, `training`, `backtest`, `export`.
- `docs/` — Data contracts, Crank integration, and references.
- `tests/` — Unit and integration tests; fixtures in `tests/fixtures/`.

---

## Setup

```bash
python -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -e .
pip install -e ".[dev]"    # optional: pytest for tests
```

Place Parquet files (from Crank’s pipeline or Binance-style exports) in `data/` or set paths in config/notebooks. Run tests: `pytest tests/`.

---

## Usage

- **Load data:** `mentat.loaders.load_snapshots(path)` or `load_snapshots_from_directory(dir_path)` — schema matches Crank (see `docs/DATA_CONTRACTS.md`).
- **Features:** `mentat.features.compute_features(row)`, `export_feature_config(path)` for Crank.
- **Labeling / splits:** `mentat.labeling.compute_forward_returns`, `label_direction`, `time_split`.
- **Train:** `mentat.training.train_classifier`; document hyperparameters and periods.
- **Backtest:** `mentat.backtest.run_backtest(df, model, ...)` — metrics align with Crank’s `BacktestResult`.
- **Export:** `mentat.export.export_sklearn_to_onnx`, `write_short_doc`; emit ONNX + feature config + short doc to `models/`.
- **End-to-end:** `mentat.run_pipeline(mentat.PipelineConfig(data_path=..., output_dir=...))` runs load → features → label → split → train → backtest → export in one call.
- **CLI:** `mentat --data path.parquet --output models [--model-name NAME] [--min-sharpe R] [--max-drawdown-pct PCT] ...` runs the same pipeline from the command line.
- **Walk-forward:** `mentat.labeling.walk_forward_splits(df, n_folds=5)` yields (train_df, val_df, train_range, val_range) for expanding-window validation.
- **Example:** `python examples/run_pipeline.py` runs the pipeline on synthetic data; see [examples/README.md](examples/README.md).
- **Config file:** `mentat --config examples/pipeline_config.toml` (or your own TOML with a `[pipeline]` section); CLI flags override the file.
- **Walk-forward example:** `python examples/walk_forward_validation.py --data path.parquet` runs expanding-window validation across folds.
- **Validate export:** `python examples/validate_export.py --onnx models/model.onnx --feature-config models/model_feature_config.json` checks ONNX and feature config shapes (requires `onnxruntime`).

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the phased checklist aligned with Crank’s Phase 2 — ML/Quant Research & Inference.

---

## License

Same as Crank (see Crank repo for license details). This project is part of the same hybrid ML/quant system.
