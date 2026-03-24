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
import sys
from pathlib import Path

# Add project root when run as script
if __name__ == "__main__":
    _root = Path(__file__).resolve().parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

from mentat.backtest import run_backtest_onnx


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run backtest with ONNX model and output metrics JSON for Crank parity."
    )
    parser.add_argument("--data", type=Path, required=True, help="Parquet snapshot file")
    parser.add_argument("--onnx", type=Path, required=True, help="ONNX model file")
    parser.add_argument("--feature-config", type=Path, required=True, help="Feature config JSON")
    parser.add_argument("--output", type=Path, default=None, help="Write metrics JSON here")
    parser.add_argument(
        "--output-equity-curve",
        type=Path,
        default=None,
        metavar="PATH",
        help="Write equity curve and trade_pnls to JSON (for Backtest Lab or analysis).",
    )
    parser.add_argument("--buy-threshold", type=float, default=0.0)
    parser.add_argument("--sell-threshold", type=float, default=0.0)
    parser.add_argument("--latency-snapshots", type=int, default=0)
    parser.add_argument("--starting-equity", type=float, default=100_000.0)
    parser.add_argument("--slippage-ticks", type=float, default=0.0)
    parser.add_argument("--taker-fee-rate", type=float, default=0.02)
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
            output_equity_curve_path=args.output_equity_curve,
            buy_threshold=args.buy_threshold,
            sell_threshold=args.sell_threshold,
            latency_snapshots=args.latency_snapshots,
            starting_equity=args.starting_equity,
            slippage_ticks=args.slippage_ticks,
            taker_fee_rate=args.taker_fee_rate,
            size=args.size,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"Sharpe={result.sharpe_ratio:.4f} net_pnl={result.net_pnl:.2f} num_trades={result.num_trades}")
    if args.output:
        print(f"Wrote {args.output}")
    if args.output_equity_curve:
        print(f"Wrote equity curve: {args.output_equity_curve}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
