# Mentat Roadmap

This roadmap is the **Research Application** track of the hybrid ML/quant system. The other track (FeaturePipe, inference, StrategyContext) is implemented in [Crank](https://github.com/madmansn0w/crank). Full system spec: Crank’s [docs/ML_QUANT_ROADMAP.md](https://github.com/madmansn0w/crank/blob/main/docs/ML_QUANT_ROADMAP.md).

---

## Phase 1: Research Application (this repo)

### 1. Data & schema

- [ ] Define and document snapshot schema (Parquet) shared with Crank.
  - Columns: `timestamp` (UInt64), `bid_prices`, `bid_qtys`, `ask_prices`, `ask_qtys` (list of float).
  - See [docs/DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md) and Crank’s `BacktestEngine::load_data`.
- [ ] Implement loader for Parquet snapshots (single file or directory); support multiple symbols and time ranges for train/val/test splits.
- [ ] Optional: consume live or replay data from Crank (e.g. Crank writes snapshots to file/queue).

### 2. Feature engineering

- [ ] Implement feature engineering pipeline: feature list, formulas, window lengths.
- [ ] Document feature vector schema (names, types, order) so Crank’s FeaturePipe can mirror it.
- [ ] Emit feature config artifact (e.g. JSON/TOML) with names, order, and normalization params for Crank.

### 3. Labeling & train/val/test

- [ ] Implement labeling rule (e.g. forward return over N steps or N seconds).
- [ ] Document train/validation/test split policy and minimum sample counts; avoid look-ahead.
- [ ] Optional: walk-forward or rolling validation to align with backtest.

### 4. Training & validation

- [ ] Train at least one model (e.g. classifier for direction or regressor for score).
- [ ] Validate with proper metrics; document hyperparameters and data periods.

### 5. Backtesting

- [ ] Run backtests: at each snapshot, compute features → model inference → map output to signal (e.g. threshold on score → buy/sell/none).
- [ ] Compute PnL, Sharpe, Sortino, max drawdown, win rate (same metrics as Crank’s `BacktestResult`).
- [ ] Validate that the ML strategy is profitable and robust before exporting.

### 6. Model export & artifacts

- [ ] Export model to ONNX; document input tensor shape/name and output shape/meaning.
- [ ] Document preprocessing (normalization, feature order) so Crank’s inference matches.
- [ ] Produce feature config artifact (names, order, normalization) for Crank.
- [ ] Write short doc: labeling rule, train/val/test periods, thresholds used to convert model output to signals.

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
