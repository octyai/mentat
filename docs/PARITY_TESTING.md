# Backtest parity testing (Mentat vs Crank)

This guide describes how to run a Mentat backtest and compare its metrics with Crank’s backtest on the **same Parquet data and same ONNX model**, so you can validate that Crank’s FeaturePipe and inference match Mentat’s contracts.

---

## 1. Produce artifacts in Mentat

From the Mentat repo:

```bash
# Train and export (use a fixed dataset and options for reproducibility)
mentat --data path/to/snapshots.parquet --output parity_artifacts --model-name parity_model

# Optional: use a config file for full control (split ratios, thresholds, etc.)
mentat --config parity_config.toml --output parity_artifacts
```

You should get:

- `parity_artifacts/parity_model.onnx`
- `parity_artifacts/parity_model_feature_config.json`
- `parity_artifacts/parity_model_short_doc.md`

Use the **same Parquet file** for the next step (and for Crank).

---

## 2. Run Mentat backtest and write metrics JSON

Using the **same Parquet** and the exported ONNX + feature config:

```bash
python examples/backtest_parity_metrics.py \
  --data path/to/snapshots.parquet \
  --onnx parity_artifacts/parity_model.onnx \
  --feature-config parity_artifacts/parity_model_feature_config.json \
  --output mentat_metrics.json
```

If you used non-default backtest options when training (e.g. `--latency-snapshots 1`, `--slippage-bps 5`), pass the same here:

```bash
python examples/backtest_parity_metrics.py \
  --data path/to/snapshots.parquet \
  --onnx parity_artifacts/parity_model.onnx \
  --feature-config parity_artifacts/parity_model_feature_config.json \
  --output mentat_metrics.json \
  --latency-snapshots 1 --slippage-bps 5 --buy-threshold 0.0 --sell-threshold 0.0
```

`mentat_metrics.json` will contain the same fields as Crank’s `BacktestResult` (e.g. `total_pnl`, `net_pnl`, `sharpe_ratio`, `sortino_ratio`, `max_drawdown`, `num_trades`, `win_rate`, `final_equity`).

---

## 3. Run Crank backtest on the same data and model

In the Crank repo, run the backtest using:

- The **same Parquet file** as in step 2.
- The **same ONNX model** and **same feature config** (or equivalent config in Crank’s format).
- The **same backtest parameters** (latency, slippage, thresholds, etc.) if Crank exposes them.

Export or log Crank’s backtest result (same fields: `net_pnl`, `sharpe_ratio`, `num_trades`, etc.).

---

## 4. Compare metrics

Compare the two outputs field by field. Small numerical differences (e.g. floating point or ordering) may be acceptable; large differences suggest a mismatch in:

- Feature formulas or order (FeaturePipe vs Mentat’s `compute_features`).
- Normalization (if Mentat trained with `scale=True`, feature config includes `normalization`; Crank must apply the same (x - mean) / std).
- Fill logic (latency, slippage, fees) or signal thresholds.

For a first pass, focus on:

- `num_trades` — should match if signals and fill logic align.
- `net_pnl` — should be close if fills and fees match.
- `sharpe_ratio` / `sortino_ratio` — derived from equity curve; should be close if PnL and curve construction match.

---

## 5. Checklist

- [ ] Same Parquet file used in Mentat and Crank.
- [ ] Same ONNX and feature config (and normalization, if present).
- [ ] Same backtest parameters (latency_snapshots, slippage, fees, thresholds).
- [ ] Mentat metrics written to JSON via `backtest_parity_metrics.py`.
- [ ] Crank backtest result captured for the same run.
- [ ] Compare `num_trades`, `net_pnl`, `sharpe_ratio` (and others as needed).

See [CRANK_INTEGRATION.md](CRANK_INTEGRATION.md) for data contracts and artifact formats.
