#!/usr/bin/env python3
"""Run backtest with an exported ONNX model and write metrics to JSON for Crank parity comparison.

Loads Parquet data and ONNX + feature config, runs the same backtest loop as the pipeline,
and outputs BacktestResult fields to a JSON file so Crank can be run on the same data/model
and metrics compared.

Usage:
    python examples/backtest_parity_metrics.py --data path.parquet --onnx model.onnx --feature-config feature_config.json
    python examples/backtest_parity_metrics.py --data path.parquet --onnx model.onnx --feature-config feature_config.json --output metrics.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Add project root when run as script
if __name__ == "__main__":
    _root = Path(__file__).resolve().parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

from dataclasses import asdict

from mentat.backtest import run_backtest, BacktestConfig, BacktestResult
from mentat.features.config import load_feature_config
from mentat.loaders import load_snapshots


def _make_onnx_predict_fn(onnx_path: Path, num_features: int):
    """Return predict_fn(X) for run_backtest. X is (batch, num_features) float."""
    import onnxruntime as ort
    import numpy as np
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    output_name = session.get_outputs()[0].name

    def predict_fn(X):
        X = np.asarray(X, dtype=np.float32)
        if X.ndim == 1:
            X = X.reshape(1, -1)
        out = session.run([output_name], {input_name: X})[0]
        out = np.asarray(out).ravel()
        return out
    return predict_fn


def _scaler_from_normalization(config: dict) -> "object | None":
    """Build a scaler-like object with .transform(X) from feature config normalization, or None."""
    norm = config.get("normalization")
    if not norm:
        return None
    names = config.get("feature_names", [])
    if not names:
        return None
    from sklearn.preprocessing import StandardScaler
    import numpy as np
    scaler = StandardScaler()
    scaler.mean_ = np.array([norm[n]["mean"] for n in names], dtype=np.float64)
    scaler.scale_ = np.array([norm[n]["std"] for n in names], dtype=np.float64)
    scaler.n_features_in_ = len(names)
    return scaler


def run_backtest_onnx(
    data_path: Path,
    onnx_path: Path,
    feature_config_path: Path,
    *,
    output_path: Path | None = None,
    buy_threshold: float = 0.0,
    sell_threshold: float = 0.0,
    latency_snapshots: int = 0,
    starting_equity: float = 100_000.0,
    slippage_bps: float = 0.0,
    taker_fee_bps: float = 10.0,
    size: float = 1.0,
) -> BacktestResult:
    """Run backtest using ONNX model and data; return BacktestResult (and optionally write JSON)."""
    df = load_snapshots(data_path)
    df = df.sort_values("timestamp").reset_index(drop=True)
    config = load_feature_config(feature_config_path)
    num_features = len(config.get("feature_names", []))
    if num_features == 0:
        raise ValueError("Feature config has no feature_names")
    predict_fn = _make_onnx_predict_fn(onnx_path, num_features)
    scaler = _scaler_from_normalization(config)
    backtest_cfg = BacktestConfig(
        size=size,
        taker_fee_bps=taker_fee_bps,
        slippage_bps=slippage_bps,
        starting_equity=starting_equity,
        latency_snapshots=latency_snapshots,
    )
    result = run_backtest(
        df,
        model=None,
        predict_fn=predict_fn,
        config=backtest_cfg,
        buy_threshold=buy_threshold,
        sell_threshold=sell_threshold,
        scaler=scaler,
    )
    if output_path:
        with open(output_path, "w") as f:
            json.dump(asdict(result), f, indent=2)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run backtest with ONNX model and output metrics JSON for Crank parity."
    )
    parser.add_argument("--data", type=Path, required=True, help="Parquet snapshot file")
    parser.add_argument("--onnx", type=Path, required=True, help="ONNX model file")
    parser.add_argument("--feature-config", type=Path, required=True, help="Feature config JSON")
    parser.add_argument("--output", type=Path, default=None, help="Write metrics JSON here")
    parser.add_argument("--buy-threshold", type=float, default=0.0)
    parser.add_argument("--sell-threshold", type=float, default=0.0)
    parser.add_argument("--latency-snapshots", type=int, default=0)
    parser.add_argument("--starting-equity", type=float, default=100_000.0)
    parser.add_argument("--slippage-bps", type=float, default=0.0)
    parser.add_argument("--taker-fee-bps", type=float, default=10.0)
    parser.add_argument("--size", type=float, default=1.0)
    args = parser.parse_args()

    if not args.data.is_file():
        print(f"Error: data file not found: {args.data}", file=sys.stderr)
        return 1
    if not args.onnx.is_file():
        print(f"Error: ONNX file not found: {args.onnx}", file=sys.stderr)
        return 1
    if not args.feature_config.is_file():
        print(f"Error: feature config not found: {args.feature_config}", file=sys.stderr)
        return 1

    try:
        result = run_backtest_onnx(
            args.data,
            args.onnx,
            args.feature_config,
            output_path=args.output,
            buy_threshold=args.buy_threshold,
            sell_threshold=args.sell_threshold,
            latency_snapshots=args.latency_snapshots,
            starting_equity=args.starting_equity,
            slippage_bps=args.slippage_bps,
            taker_fee_bps=args.taker_fee_bps,
            size=args.size,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"Sharpe={result.sharpe_ratio:.4f} net_pnl={result.net_pnl:.2f} num_trades={result.num_trades}")
    if args.output:
        print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
