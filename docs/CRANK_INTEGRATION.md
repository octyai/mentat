# Crank Integration

Mentat is the **Research Application** for the [Crank](https://github.com/madmansn0w/crank) trading framework. Crank runs live inference using artifacts produced here. This doc summarizes the data contracts and where they are implemented so both codebases stay aligned.

---

## High-level flow

1. **Mentat:** Load Parquet (shared schema) → features → train → backtest → export ONNX + feature config.
2. **Crank:** Load ONNX at startup; on each book update: FeaturePipe computes same features → Inference runs model → strategies receive `book` + `features` + `ml_score`.

The single source of truth for the full hybrid system is Crank’s [docs/ML_QUANT_ROADMAP.md](https://github.com/madmansn0w/crank/blob/main/docs/ML_QUANT_ROADMAP.md).

---

## How to produce artifacts for Crank

- **Pipeline (Python):** `from mentat import run_pipeline, PipelineConfig; run_pipeline(PipelineConfig(data_path="data.parquet", output_dir="models", model_name="my_model"))` runs load → features → label → split → train → backtest → export. Optional `min_sharpe_for_export` / `max_drawdown_pct_for_export` refuse export if backtest fails thresholds.
- **CLI:** `mentat --data path.parquet --output models [--model-name NAME] [--min-sharpe R] [--max-drawdown-pct PCT]` (or `python -m mentat ...`). Use `--from-dir` if `--data` is a directory of Parquet files. Optional: `--model-type regressor` (train on forward return; default classifier), `--alpha A` (Ridge when regressor), `--min-samples-per-class N`, `--latency-snapshots N`, `--slippage-bps`, `--starting-equity`, `--features imbalance,spread_pct` (feature subset).
- **Config file:** `mentat --config path/to/config.toml` loads options from a TOML file (`[pipeline]` section). See `examples/pipeline_config.toml`. CLI flags override config.
- **Checklist before handing off:** (1) `*.onnx` exists; (2) `*_feature_config.json` has same feature order as training; (3) `*_short_doc.md` documents labeling rule, periods, and signal thresholds; (4) optionally run `python examples/validate_export.py --onnx ... --feature-config ...` to verify ONNX and feature config shapes.
- **Crank replay / live data:** If Crank writes Parquet with the same snapshot schema, Mentat can load it directly. See [CRANK_REPLAY.md](CRANK_REPLAY.md).

---

## 1. Snapshot schema (shared)

Used by both Mentat (data loading) and Crank (backtest `BacktestEngine::load_data`).

| Column       | Type        | Description                          |
|-------------|-------------|--------------------------------------|
| `timestamp` | UInt64      | Unix timestamp (ms or s, be consistent). |
| `bid_prices`| List<Float64>| Bid prices, best first (descending).  |
| `bid_qtys`  | List<Float64>| Bid quantities, same order as prices. |
| `ask_prices`| List<Float64>| Ask prices, best first (ascending).  |
| `ask_qtys`  | List<Float64>| Ask quantities, same order as prices. |

- Crank reference: `src/backtest_engine.rs` — `load_data`, `HistoricalSnapshot`.
- Mentat: implement loader in `src/` that reads this schema; use same column names and types for any Parquet you produce so Crank can read it.

---

## 2. Feature vector contract

- **Owner:** Mentat defines the feature list, formulas, order, and types (e.g. all f64).
- **Artifact:** Feature config file (e.g. JSON/TOML) with: ordered feature names, types, optional normalization (mean/std or min/max), window lengths.
- **Crank:** FeaturePipe in Crank must produce a vector in the **exact same order** and use the same formulas so live features match training.
- **Mentat:** Implement feature computation in `src/features/`; export the schema and any normalization params in the feature config consumed by Crank.

Document any formulas that Crank must mirror (e.g. imbalance = (bid_vol - ask_vol) / (bid_vol + ask_vol) at best bid/ask, spread, depth sums). Crank’s order book already has `imbalance()` in `src/order_book.rs`; multi-level or windowed features must be defined here and replicated there.

---

## 3. Model contract (ONNX)

- **Format:** ONNX.
- **Input:** Document tensor name and shape (e.g. `float_input`, shape `[1, num_features]`). Feature order must match the feature vector contract.
- **Output:** Document tensor name and meaning (e.g. single score in `[1, 1]`, or three logits for buy/hold/sell in `[1, 3]`). Document how Crank should interpret it (e.g. threshold above 0.5 → buy, below 0.5 → sell).
- **Preprocessing:** Any normalization applied before calling the model must be documented (and applied in Crank before inference).

Mentat exports the `.onnx` file and a short doc (or section in feature config) describing input name/shape, output name/shape, and signal thresholds. Crank’s inference layer uses this to load the model and map output to strategy signals.

---

## 4. Artifacts to deliver to Crank

1. **Trained model:** `*.onnx`
2. **Feature config:** Feature names, order, types, normalization params (file path or embedded in config).
3. **Short doc:** Labeling rule, train/val/test periods, thresholds for converting model output to buy/sell/none.

Crank does not run training or research code; it only loads these artifacts and runs inference.

---

## 5. Backtest parity

See **[PARITY_TESTING.md](PARITY_TESTING.md)** for a step-by-step guide to running Mentat backtest, then Crank backtest on the same data/model and comparing metrics.

Mentat's backtest supports `latency_snapshots` (fill N snapshots after the signal; 0 = same bar). Set it in pipeline config or via `--latency-snapshots N` to match Crank's fill delay when testing parity. To compare metrics: run `python examples/backtest_parity_metrics.py --data test.parquet --onnx model.onnx --feature-config feature_config.json --output mentat_metrics.json`, then run Crank's backtest on the same data/model and compare the JSON fields (e.g. `net_pnl`, `sharpe_ratio`, `num_trades`).

Crank’s backtest engine will run the same pipeline (FeaturePipe + Inference) on the same Parquet data. For a given snapshot stream and model, Mentat’s backtest metrics (PnL, Sharpe, Sortino, drawdown) should align with Crank’s backtest once FeaturePipe and inference match the feature config and ONNX contract. Use this to validate that Crank’s implementation is correct.
