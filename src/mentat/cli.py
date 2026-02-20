# CLI entry point: run pipeline from the command line.

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    """Run the Mentat pipeline from the command line. Returns 0 on success, 1 on error."""
    parser = argparse.ArgumentParser(
        description="Mentat — Research application for Crank. Run the full pipeline: load Parquet → features → label → split → train → backtest → export.",
    )
    parser.add_argument(
        "--config",
        metavar="PATH",
        help="Load options from a TOML file ([pipeline] section). CLI flags override config file.",
    )
    parser.add_argument(
        "--data",
        metavar="PATH",
        help="Path to Parquet file or directory. Required unless set in --config.",
    )
    parser.add_argument(
        "--from-dir",
        action="store_true",
        help="Treat --data as a directory and load all *.parquet files.",
    )
    parser.add_argument(
        "--output",
        default="models",
        metavar="DIR",
        help="Output directory for ONNX, feature config, and short doc (default: models).",
    )
    parser.add_argument(
        "--model-name",
        default="model",
        metavar="NAME",
        help="Base name for exported artifacts (default: model).",
    )
    parser.add_argument(
        "--train-ratio",
        type=float,
        default=0.7,
        help="Fraction of data for training (default: 0.7).",
    )
    parser.add_argument(
        "--val-ratio",
        type=float,
        default=0.15,
        help="Fraction for validation (default: 0.15).",
    )
    parser.add_argument(
        "--test-ratio",
        type=float,
        default=0.15,
        help="Fraction for test/backtest (default: 0.15).",
    )
    parser.add_argument(
        "--min-train",
        type=int,
        default=100,
        help="Minimum training rows (default: 100).",
    )
    parser.add_argument(
        "--min-val",
        type=int,
        default=20,
        help="Minimum validation rows (default: 20).",
    )
    parser.add_argument(
        "--min-test",
        type=int,
        default=20,
        help="Minimum test rows (default: 20).",
    )
    parser.add_argument(
        "--forward-steps",
        type=int,
        default=1,
        metavar="N",
        help="Forward return horizon for labeling (default: 1).",
    )
    parser.add_argument(
        "--min-samples-per-class",
        type=int,
        default=None,
        metavar="N",
        help="Require at least N labels per class (1 and -1) or refuse to train (optional).",
    )
    parser.add_argument(
        "--min-sharpe",
        type=float,
        default=None,
        metavar="R",
        help="Minimum backtest Sharpe to allow export (optional).",
    )
    parser.add_argument(
        "--max-drawdown-pct",
        type=float,
        default=None,
        metavar="PCT",
        help="Maximum allowed backtest drawdown %% to allow export (optional).",
    )
    parser.add_argument(
        "--latency-snapshots",
        type=int,
        default=0,
        metavar="N",
        help="Backtest fill delay in snapshots (0 = same bar; default 0).",
    )
    parser.add_argument(
        "--slippage-bps",
        type=float,
        default=0.0,
        metavar="BPS",
        help="Backtest slippage in basis points (default 0).",
    )
    parser.add_argument(
        "--starting-equity",
        type=float,
        default=100_000.0,
        metavar="EQ",
        help="Backtest starting equity (default 100000).",
    )
    parser.add_argument(
        "--features",
        metavar="NAMES",
        help="Comma-separated feature subset (e.g. imbalance,spread_pct). Must be subset of default features.",
    )
    parser.add_argument(
        "--model-type",
        choices=["classifier", "regressor"],
        default="classifier",
        help="Train classifier (direction label) or regressor (forward return as target; default: classifier).",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=1.0,
        metavar="A",
        help="Ridge regularization when --model-type regressor (default 1.0).",
    )
    args = parser.parse_args()

    from mentat.pipeline import run_pipeline, PipelineConfig
    from mentat.pipeline.config_loader import load_config

    if args.config:
        config = load_config(Path(args.config))
        # Override with CLI flags when explicitly set (non-default or present)
        if args.data is not None:
            config.data_path = Path(args.data)
        if args.from_dir:
            config.from_directory = True
        if args.output != "models":
            config.output_dir = Path(args.output)
        if args.model_name != "model":
            config.model_name = args.model_name
        if args.train_ratio != 0.7:
            config.train_ratio = args.train_ratio
        if args.val_ratio != 0.15:
            config.val_ratio = args.val_ratio
        if args.test_ratio != 0.15:
            config.test_ratio = args.test_ratio
        if args.min_train != 100:
            config.min_train = args.min_train
        if args.min_val != 20:
            config.min_val = args.min_val
        if args.min_test != 20:
            config.min_test = args.min_test
        if args.forward_steps != 1:
            config.forward_n_steps = args.forward_steps
        if args.min_samples_per_class is not None:
            config.min_samples_per_class = args.min_samples_per_class
        if args.min_sharpe is not None:
            config.min_sharpe_for_export = args.min_sharpe
        if args.max_drawdown_pct is not None:
            config.max_drawdown_pct_for_export = args.max_drawdown_pct
        if args.latency_snapshots != 0:
            config.latency_snapshots = args.latency_snapshots
        if args.slippage_bps != 0.0:
            config.slippage_bps = args.slippage_bps
        if args.starting_equity != 100_000.0:
            config.starting_equity = args.starting_equity
        if args.features is not None:
            config.feature_names_override = [s.strip() for s in args.features.split(",") if s.strip()]
        if args.model_type != "classifier":
            config.model_type = args.model_type
        if args.alpha != 1.0:
            config.alpha = args.alpha
    else:
        if args.data is None:
            parser.error("--data PATH is required when not using --config")
        config = PipelineConfig(
            data_path=Path(args.data),
            from_directory=args.from_dir,
            output_dir=Path(args.output),
            model_name=args.model_name,
            train_ratio=args.train_ratio,
            val_ratio=args.val_ratio,
            test_ratio=args.test_ratio,
            min_train=args.min_train,
            min_val=args.min_val,
            min_test=args.min_test,
            forward_n_steps=args.forward_steps,
            min_samples_per_class=args.min_samples_per_class,
            min_sharpe_for_export=args.min_sharpe,
            max_drawdown_pct_for_export=args.max_drawdown_pct,
            latency_snapshots=args.latency_snapshots,
            slippage_bps=args.slippage_bps,
            starting_equity=args.starting_equity,
            feature_names_override=([s.strip() for s in args.features.split(",") if s.strip()] if args.features else None),
            model_type=args.model_type,
            alpha=args.alpha,
        )
    try:
        result = run_pipeline(config)
    except (ValueError, FileNotFoundError, NotADirectoryError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"Exported: {result.onnx_path}, {result.feature_config_path}, {result.short_doc_path}")
    print(f"Backtest: Sharpe={result.backtest_result.sharpe_ratio:.4f}, net_pnl={result.backtest_result.net_pnl:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
