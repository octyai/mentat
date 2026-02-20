# Examples

## run_pipeline.py

Runs the full Mentat pipeline (load Parquet → features → label → split → train → backtest → export).

**From repo root:**

```bash
# Demo with synthetic data (writes artifacts to models/)
python examples/run_pipeline.py

# Your own Parquet file
python examples/run_pipeline.py --data path/to/snapshots.parquet --output my_models --model-name my_model
```

Requires the package to be installed (`pip install -e .`) or run with `PYTHONPATH=src` so `mentat` is importable.
