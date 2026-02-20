#!/usr/bin/env python3
"""Example: run the full pipeline on synthetic data or a Parquet path you provide.

Usage:
  # From repo root (generates a small synthetic Parquet in /tmp for demo):
  python examples/run_pipeline.py

  # With your own Parquet file:
  python examples/run_pipeline.py --data path/to/snapshots.parquet --output my_models
"""

from __future__ import annotations

import argparse
import tempfile
import sys
from pathlib import Path

# Add src to path so mentat is importable when run from examples/
repo_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(repo_root / "src"))

from mentat import run_pipeline, PipelineConfig
from mentat.loaders import load_snapshots


def _make_demo_parquet(path: Path, n_rows: int = 200) -> None:
    """Write a small synthetic Parquet with Crank schema for demo."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
    fixture = repo_root / "tests" / "fixtures" / "snapshots.parquet"
    if fixture.exists():
        df = load_snapshots(fixture)
    else:
        df = None
    rows = []
    for i in range(n_rows):
        shift = 0.01 * (i - n_rows // 2)
        if df is not None and len(df) > 0:
            base = df.iloc[i % len(df)].to_dict()
            bp = base.get("bid_prices"); ap = base.get("ask_prices")
            bq = base.get("bid_qtys"); aq = base.get("ask_qtys")
            bp = list(bp) if bp is not None else [100.0]
            ap = list(ap) if ap is not None else [101.0]
            bq = list(bq) if bq is not None else [1.0]
            aq = list(aq) if aq is not None else [1.0]
            rows.append({
                "timestamp": np.uint64(1000 + i),
                "bid_prices": [float(p) + shift for p in bp],
                "bid_qtys": bq,
                "ask_prices": [float(p) + shift for p in ap],
                "ask_qtys": aq,
            })
        else:
            rows.append({
                "timestamp": np.uint64(1000 + i),
                "bid_prices": [100.0 + shift],
                "bid_qtys": [1.0],
                "ask_prices": [101.0 + shift],
                "ask_qtys": [1.0],
            })
    table = pa.table({
        "timestamp": pa.array([r["timestamp"] for r in rows], type=pa.uint64()),
        "bid_prices": pa.array([r["bid_prices"] for r in rows], type=pa.list_(pa.float64())),
        "bid_qtys": pa.array([r["bid_qtys"] for r in rows], type=pa.list_(pa.float64())),
        "ask_prices": pa.array([r["ask_prices"] for r in rows], type=pa.list_(pa.float64())),
        "ask_qtys": pa.array([r["ask_qtys"] for r in rows], type=pa.list_(pa.float64())),
    })
    pq.write_table(table, path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Mentat pipeline (load → train → backtest → export).")
    parser.add_argument("--data", default=None, help="Path to Parquet file. If omitted, a synthetic demo file is used.")
    parser.add_argument("--output", default="models", help="Output directory (default: models).")
    parser.add_argument("--model-name", default="example_model", help="Base name for artifacts (default: example_model).")
    parser.add_argument("--min-train", type=int, default=30, help="Min training rows (default: 30).")
    parser.add_argument("--min-val", type=int, default=10, help="Min validation rows (default: 10).")
    parser.add_argument("--min-test", type=int, default=10, help="Min test rows (default: 10).")
    args = parser.parse_args()

    if args.data:
        data_path = Path(args.data)
        if not data_path.exists():
            print(f"Data path not found: {data_path}", file=sys.stderr)
            return 1
    else:
        with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as f:
            data_path = Path(f.name)
        _make_demo_parquet(data_path)
        try:
            config = PipelineConfig(
                data_path=data_path,
                output_dir=Path(args.output),
                model_name=args.model_name,
                min_train=args.min_train,
                min_val=args.min_val,
                min_test=args.min_test,
            )
            result = run_pipeline(config)
        finally:
            data_path.unlink(missing_ok=True)
        print(f"Exported: {result.onnx_path}, {result.feature_config_path}, {result.short_doc_path}")
        print(f"Backtest: Sharpe={result.backtest_result.sharpe_ratio:.4f}, net_pnl={result.backtest_result.net_pnl:.2f}")
        return 0

    config = PipelineConfig(
        data_path=data_path,
        output_dir=Path(args.output),
        model_name=args.model_name,
        min_train=args.min_train,
        min_val=args.min_val,
        min_test=args.min_test,
    )
    try:
        result = run_pipeline(config)
    except ValueError as e:
        print(f"Pipeline failed: {e}", file=sys.stderr)
        return 1
    print(f"Exported: {result.onnx_path}, {result.feature_config_path}, {result.short_doc_path}")
    print(f"Backtest: Sharpe={result.backtest_result.sharpe_ratio:.4f}, net_pnl={result.backtest_result.net_pnl:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
