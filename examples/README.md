# Examples

## run_pipeline.py

Runs the full Mentat pipeline (load Parquet → features → label → split → train → backtest → export).

```bash
# Demo with synthetic data (writes artifacts to models/)
python examples/run_pipeline.py

# Your own Parquet file
python examples/run_pipeline.py --data path/to/snapshots.parquet --output my_models --model-name my_model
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
