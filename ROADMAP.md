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
