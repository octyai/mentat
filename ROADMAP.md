# Mentat Roadmap

This roadmap is the **Research Application** track of the hybrid ML/quant system. The other track (FeaturePipe, inference, StrategyContext) is implemented in [Crank](https://github.com/madmansn0w/crank). Full system spec: Crank’s [docs/ML_QUANT_ROADMAP.md](https://github.com/madmansn0w/crank/blob/main/docs/ML_QUANT_ROADMAP.md).

---

## Phase 1: Research Application (this repo)

### 1. Data & schema

- [x] Define and document snapshot schema (Parquet) shared with Crank.
  - Columns: `timestamp` (UInt64), `bid_prices`, `bid_qtys`, `ask_prices`, `ask_qtys` (list of float).
  - See [docs/DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md) and Crank’s `BacktestEngine::load_data`.
- [x] Implement loader for Parquet snapshots (single file or directory); support multiple symbols and time ranges for train/val/test splits.
- [x] Optional: consume live or replay data from Crank — same Parquet schema; Crank writes, Mentat loads. See [docs/CRANK_REPLAY.md](docs/CRANK_REPLAY.md).

### 2. Feature engineering

- [x] Implement feature engineering pipeline: feature list, formulas, window lengths.
- [x] Document feature vector schema (names, types, order) so Crank’s FeaturePipe can mirror it.
- [x] Emit feature config artifact (e.g. JSON/TOML) with names, order, and normalization params for Crank.

### 3. Labeling & train/val/test

- [x] Implement labeling rule (e.g. forward return over N steps or N seconds).
- [x] Document train/validation/test split policy and minimum sample counts; avoid look-ahead.
- [x] Optional: walk-forward or rolling validation to align with backtest (`mentat.labeling.walk_forward_splits`).

### 4. Training & validation

- [x] Train at least one model (e.g. classifier for direction or regressor for score).
- [x] Validate with proper metrics; document hyperparameters and data periods.

### 5. Backtesting

- [x] Run backtests: at each snapshot, compute features → model inference → map output to signal (e.g. threshold on score → buy/sell/none).
- [x] Compute PnL, Sharpe, Sortino, max drawdown, win rate (same metrics as Crank’s `BacktestResult`).
- [x] Validate that the ML strategy is profitable and robust before exporting (optional `min_sharpe_for_export` / `max_drawdown_pct_for_export` in pipeline; CLI `--min-sharpe`, `--max-drawdown-pct`).

### 6. Model export & artifacts

- [x] Export model to ONNX; document input tensor shape/name and output shape/meaning.
- [x] Document preprocessing (normalization, feature order) so Crank’s inference matches.
- [x] Produce feature config artifact (names, order, normalization) for Crank.
- [x] Write short doc: labeling rule, train/val/test periods, thresholds used to convert model output to signals.

---

## Phase 1.5: Polish & Crank parity support (this repo)

- [x] Backtest `latency_snapshots`: fill N snapshots after signal (same semantics as Crank); pipeline/CLI/config.
- [x] Validate-export script: load ONNX + feature config, run one inference, check shapes (`examples/validate_export.py`).
- [x] Pipeline/CLI: `slippage_bps`, `starting_equity`, `min_samples_per_class` (optional label-balance check before training).
- [x] **Optional:** Parity script: `examples/backtest_parity_metrics.py` runs backtest with ONNX + Parquet and writes BacktestResult to JSON for Crank comparison.
- [x] **Optional:** Export scaler mean/std in feature config (from training data) so Crank can apply the same normalization; document in DATA_CONTRACTS; parity script applies it when present.

---

## Future (Mentat)

Optional extensions to the research app; not required for Phase 2.

- [x] **Parity testing guide:** Step-by-step doc for running Mentat backtest, then Crank backtest on the same data/model and comparing metrics. See [docs/PARITY_TESTING.md](docs/PARITY_TESTING.md).
- [x] **Regressor support:** Train a regressor (e.g. predict forward return), export to ONNX; document output meaning for Crank (short doc: continuous score, val_r2/val_mae; DATA_CONTRACTS and signal thresholds).
- [x] **Configurable feature list:** Pipeline/CLI/config support optional feature subset (`feature_names_override`, `--features`, TOML `feature_names`); export and backtest use the subset.

---

## Future (Mentat) v2 / Backlog

Optional extensions; canonical checklist below. See [docs/FUTURE_OUTLOOK.md](docs/FUTURE_OUTLOOK.md) for summary and prioritization. All items keep the Crank artifact contract unchanged.

### Data and ingestion

- [x] Multiple symbols in one run: pipeline/CLI option to train on multiple symbols (concatenate or per-symbol); document symbol in short doc.
- [ ] Incremental / append load: load new Parquet and append or retrain from checkpoint for walk-forward.
- [x] Data versioning / manifest: optional manifest (JSON) with Parquet paths, timestamp ranges, optional checksums; pipeline `write_data_manifest` and `--write-data-manifest`.
- [ ] Compression and format options: document or support alternative encodings (e.g. Zstd) if Crank adopts; schema unchanged.

### Feature engineering

- [ ] Windowed / history features: extend beyond `WINDOW_LENGTH=1` (e.g. rolling mean); document in DATA_CONTRACTS and feature config for Crank FeaturePipe.
- [x] Feature selection and importance: report feature importance (sklearn |coef_|) in short doc and optional feature_importance.json.
- [ ] Pluggable feature modules: load feature sets from config or plugin; emit single ordered list and config for Crank.
- [x] Feature drift inputs: export train-set summary stats (mean, std, quantiles) per feature in `feature_stats.json` for drift monitoring; documented in DATA_CONTRACTS.

### Training and validation

- [x] Hyperparameter search: CLI/API for grid/random search over C, alpha, forward_n_steps, etc.; save best config and model.
- [ ] Multiple model types: support additional sklearn or lightweight PyTorch (e.g. RandomForest, MLP) with same ONNX + config + short doc export.
- [ ] Cross-validation reporting: k-fold or walk-forward with mean ± std of val and backtest metrics; document in short doc or report artifact.
- [ ] Calibration (classifier): optional probability calibration (e.g. Platt); document in short doc for Crank thresholds.

### Backtesting

- [x] Position sizing: configurable size per trade (fixed or fixed_fraction of equity); document in short doc when non-constant; BacktestConfig and CLI support.
- [ ] Multi-symbol backtest: run backtest across symbols; aggregate or per-symbol metrics; optional artifact for Crank Control.
- [x] Equity curve export: option to write equity curve (and optional trade list) to JSON/CSV for Backtest Lab or plotting.
- [x] Backtest scenarios: preset scenarios (high_slippage, low_liquidity) for stress-test; pipeline/CLI `backtest_scenarios`; results in short doc.

### Export and artifacts

- [x] Model versioning and registry: tag exports with version (semver or run id); optional manifest JSON and short doc Version section; GET /api/models returns version when present.
- [x] Bundle artifact: single bundle (ZIP or dir) with ONNX + feature config + short doc (`mentat bundle`; optional feature_stats and dataset manifest still backlog).
- [x] ONNX opset and runtime check: validate exported ONNX against target opset and quick onnxruntime inference check; CI or pre-export.
- [x] Short doc extensions: optional section for feature importance (|coefficient|); timestamp unit already documented; tune result / manifest link remain optional.

### APIs and Crank Control integration

- [x] Backtest API: HTTP API to submit backtest job (Parquet, model, config) and return BacktestResult (and optional equity curve).
- [x] Health and version endpoint: GET /api/health with app version for Crank Control compatibility checks.
- [x] List models: GET /api/models (ML registry first step); full ML service API (upload, drift) still backlog.
- [ ] ML service API: model registry upload/get, feature-config upload, optional drift endpoint.

### Developer experience and ops

- [x] Notebooks and examples: Jupyter notebooks for first pipeline run and run-backtest-only (parity-style); example configs in examples/.
- [x] CLI improvements: `mentat list-models`, `mentat run-backtest-only`, `mentat validate-bundle`, `mentat bundle`.
- [x] CI and parity in CI: GitHub Action runs pipeline on fixture, validate_export, and parity script (Mentat backtest → JSON); Mentat vs Crank comparison remains manual (Crank in separate repo).
- [x] Logging and observability: structured (JSON) logging when `MENTAT_JSON_LOGS=1`; see [docs/LOGGING.md](docs/LOGGING.md). Optional metrics remain backlog.

---

## Phase 2: Crank integration (Crank repo)

These items are implemented in Crank, not in Mentat. Kept here for context.

- Crank — FeaturePipe: input `OrderBook` (+ optional history), output feature vector matching this repo’s schema.
- Crank — Inference: load ONNX, run inference on feature vector, return score/class.
- Crank — StrategyContext and strategy trait extension for ML-aware strategies.
- Crank — Config (`[ml]` / `[inference]`), live path and backtest integration.
- Testing: parity between Mentat backtest and Crank backtest on same data and model.

---

## Success criteria

- Parquet data loaded and split for train/val/test.
- Feature pipeline and feature config produced and documented.
- At least one trained model backtested with Sharpe/Sortino/drawdown reported.
- ONNX model + feature config + short doc delivered for use in Crank.
