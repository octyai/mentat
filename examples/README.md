# Examples

## Notebooks

- **01_first_pipeline_run.ipynb** — Run the full pipeline from a TOML config (load → features → label → split → train → backtest → export). Good first run from the repo; use `tests/fixtures/snapshots.parquet` as `data_path` for a quick test.
- **02_run_backtest_only.ipynb** — Run backtest from an exported ONNX model and feature config (no training); optional equity curve export.

Open from the repo root so paths in the notebooks resolve (e.g. `examples/pipeline_config.toml`).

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

## mentat-serve.env

**Optional.** Example environment variables for `mentat serve` (ML API for Crank Control). You can run `mentat serve` with no env file; defaults are fine. Use this only when you want to override (e.g. different port or CORS origin). Uncomment the lines you need in `examples/mentat-serve.env`, then either: copy it to `.env` in the project root (or cwd)—`mentat serve` loads `.env` automatically—or `export` in the shell / `source examples/mentat-serve.env` before `mentat serve`. See [docs/API_CONTRACT.md](../docs/API_CONTRACT.md) and [docs/PHASE2_READINESS.md](../docs/PHASE2_READINESS.md).

```bash
# Example: override then start (optional)
export MENTAT_MODELS_DIR=models
export MENTAT_CORS_ORIGINS=http://localhost:3000
mentat serve
```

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

For a full parity workflow, see [docs/PARITY_TESTING.md](../docs/PARITY_TESTING.md). Optional: `--output-equity-curve` to write equity curve + trade_pnls to JSON; `--buy-threshold`, `--sell-threshold`, `--latency-snapshots`, etc. Requires `onnxruntime`.

**CLI:** `mentat run-backtest-only --data path.parquet --onnx model.onnx --feature-config feature_config.json [--output metrics.json] [--output-equity-curve equity.json]`

## Hyperparameter search (tune)

Grid or random search over pipeline hyperparameters (e.g. `C`, `alpha`, `forward_n_steps`). Writes the best model to the output dir and a `tune_report.json` with all trials.

```bash
# Grid: try C=0.1, 1, 10 and forward_n_steps=1, 2 (6 trials)
mentat tune --config examples/pipeline_config.toml --grid C=0.1,1,10 --grid forward_n_steps=1,2 --output models

# Random: sample 10 combinations from the grid
mentat tune --config examples/pipeline_config.toml --grid C=0.1,1,10 --grid alpha=0.1,1,10 --random 10 --metric sharpe_ratio
```

Metric options: `sharpe_ratio` (default), `net_pnl`, `-max_drawdown`. Use `--no-keep-trials` to remove trial_0, trial_1, … after copying the best.
