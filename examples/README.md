# Examples

## run_pipeline.py

Runs the full Mentat pipeline (load Parquet → features → label → split → train → backtest → export).

```bash
# Demo with synthetic data (writes artifacts to models/)
python examples/run_pipeline.py

# Your own Parquet file
python examples/run_pipeline.py --data path/to/snapshots.parquet --output my_models --model-name my_model

# Regressor (train on forward return instead of direction label)
mentat --data path/to/snapshots.parquet --output my_models --model-name my_reg --model-type regressor
```

## pipeline_config.toml

Example TOML for `mentat --config examples/pipeline_config.toml`. Paths in the file are relative to the config file. Override any option with CLI flags.

## walk_forward_validation.py

Walk-forward validation: expanding train window, validate on the next period for each fold. Prints per-fold val accuracy and mean ± std.

```bash
python examples/walk_forward_validation.py --data path/to/snapshots.parquet
python examples/walk_forward_validation.py --data path.parquet --n-folds 5 --min-train 50
```

Requires the package to be installed (`pip install -e .`) or run with `PYTHONPATH=src` so `mentat` is importable.

## validate_export.py

Validates ONNX + feature config: loads the model and config, runs one inference, and checks input/output shapes (feature dimension matches config).

```bash
python examples/validate_export.py --onnx models/model.onnx --feature-config models/model_feature_config.json
```

Requires `onnxruntime` (`pip install onnxruntime`).

## backtest_parity_metrics.py

Run backtest with an **exported ONNX model** (no training). Writes BacktestResult metrics to JSON so you can compare with Crank’s backtest on the same data and model.

```bash
python examples/backtest_parity_metrics.py --data path.parquet --onnx model.onnx --feature-config feature_config.json
python examples/backtest_parity_metrics.py --data path.parquet --onnx model.onnx --feature-config feature_config.json --output metrics.json
```

For a full parity workflow, see [docs/PARITY_TESTING.md](../docs/PARITY_TESTING.md). Optional: `--buy-threshold`, `--sell-threshold`, `--latency-snapshots`, `--starting-equity`, `--slippage-bps`, `--taker-fee-bps`, `--size`. Requires `onnxruntime`.
