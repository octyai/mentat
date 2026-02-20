# CLI entry point: run pipeline, list models, or run backtest-only from the command line.

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any


def _cmd_list_models(output_dir: Path) -> int:
    """List exported models (ONNX + feature config + short doc) in output directory."""
    if not output_dir.is_dir():
        print(f"Error: not a directory: {output_dir}", file=sys.stderr)
        return 1
    onnx_files = sorted(output_dir.glob("*.onnx"))
    if not onnx_files:
        print(f"No .onnx models in {output_dir}")
        return 0
    for onnx_path in onnx_files:
        base = onnx_path.stem
        fc = output_dir / f"{base}_feature_config.json"
        doc = output_dir / f"{base}_short_doc.md"
        fc_ok = "✓" if fc.is_file() else "—"
        doc_ok = "✓" if doc.is_file() else "—"
        print(f"  {base}")
        print(f"    onnx: {onnx_path.name}  feature_config: {fc_ok}  short_doc: {doc_ok}")
    return 0


def _cmd_validate_bundle(args: argparse.Namespace) -> int:
    """Validate a model bundle: ONNX + feature config (+ optional short doc) exist and inference/shapes OK."""
    from mentat.export.validate_export import get_onnx_opset, validate_onnx_feature_config

    onnx_path: Path | None = None
    feature_config_path: Path | None = None
    short_doc_path: Path | None = None

    if args.onnx is not None:
        if args.feature_config is None:
            print("Error: --feature-config is required when using --onnx.", file=sys.stderr)
            return 1
        onnx_path = Path(args.onnx)
        feature_config_path = Path(args.feature_config)
        if args.short_doc is not None:
            short_doc_path = Path(args.short_doc)
    elif args.model_name is not None:
        out_dir = Path(args.output_dir)
        name = args.model_name
        onnx_path = out_dir / f"{name}.onnx"
        feature_config_path = out_dir / f"{name}_feature_config.json"
        short_doc_path = out_dir / f"{name}_short_doc.md"
    else:
        print("Error: use either --model-name (with optional --output-dir) or --onnx and --feature-config.", file=sys.stderr)
        return 1

    assert onnx_path is not None and feature_config_path is not None
    if not onnx_path.is_file():
        print(f"Error: ONNX file not found: {onnx_path}", file=sys.stderr)
        return 1
    if not feature_config_path.is_file():
        print(f"Error: feature config not found: {feature_config_path}", file=sys.stderr)
        return 1
    if short_doc_path is not None and not short_doc_path.is_file():
        print(f"Error: short doc not found: {short_doc_path}", file=sys.stderr)
        return 1

    try:
        import onnxruntime as ort  # noqa: F401
    except ImportError:
        print("Error: onnxruntime not installed; pip install onnxruntime", file=sys.stderr)
        return 1

    opset = get_onnx_opset(onnx_path)
    if opset is not None:
        print(f"ONNX opset: {opset}")
    if not validate_onnx_feature_config(
        onnx_path, feature_config_path, target_opset=args.target_opset
    ):
        print("Validation failed: inference, shape check, or opset check failed.", file=sys.stderr)
        return 1
    print("Bundle OK: ONNX and feature config exist; shapes and inference check passed.")
    if short_doc_path is not None and short_doc_path.is_file():
        print(f"Short doc: {short_doc_path}")
    return 0


def _cmd_bundle(args: argparse.Namespace) -> int:
    """Create a bundle (directory or ZIP) with ONNX + feature config + short doc."""
    from mentat.export.bundle import create_bundle

    artifacts_dir = Path(args.output_dir)
    bundle_out = Path(args.out)
    as_zip = True if args.zip else None  # None = infer from path
    try:
        result = create_bundle(
            args.model_name,
            artifacts_dir,
            bundle_out,
            as_zip=as_zip,
        )
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"Bundle written: {result}")
    return 0


def _cmd_tune(args: argparse.Namespace) -> int:
    """Run hyperparameter search (grid or random) and write best model to output dir."""
    from mentat.tuning.search import TUNEABLE_PARAMS, run_grid_search, run_random_search

    from mentat.pipeline.config_loader import load_config

    if not args.config.is_file():
        print(f"Error: config file not found: {args.config}", file=sys.stderr)
        return 1
    config = load_config(args.config)
    if args.output is not None:
        config = replace(config, output_dir=Path(args.output))

    search_space: dict[str, list] = {}
    for grid_arg in args.grid:
        if "=" not in grid_arg:
            print(f"Error: --grid must be KEY=val1,val2,... (got {grid_arg!r})", file=sys.stderr)
            return 1
        key, rest = grid_arg.split("=", 1)
        key = key.strip()
        typ = TUNEABLE_PARAMS.get(key)
        if typ is None:
            print(f"Error: unknown tune param {key!r}; allowed: {list(TUNEABLE_PARAMS)}", file=sys.stderr)
            return 1
        vals = [typ(v.strip()) for v in rest.split(",") if v.strip()]
        if not vals:
            print(f"Error: no values for --grid {key}=...", file=sys.stderr)
            return 1
        search_space[key] = vals

    if not search_space:
        print("Error: at least one --grid KEY=val1,val2,... is required.", file=sys.stderr)
        return 1

    try:
        if args.random is not None:
            best_config, best_result, trials = run_random_search(
                config,
                search_space,
                args.random,
                metric=args.metric,
                keep_trials=not args.no_keep_trials,
            )
        else:
            best_config, best_result, trials = run_grid_search(
                config,
                search_space,
                metric=args.metric,
                keep_trials=not args.no_keep_trials,
            )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    n_ok = sum(1 for t in trials if t.success)
    def _metric_val(t: Any) -> float:
        if args.metric == "sharpe_ratio":
            return t.sharpe_ratio
        if args.metric == "net_pnl":
            return t.net_pnl
        return -t.max_drawdown
    best_trial = max((t for t in trials if t.success), key=_metric_val)
    print(f"Trials: {n_ok}/{len(trials)} succeeded. Best ({args.metric}): Sharpe={best_result.backtest_result.sharpe_ratio:.4f}, net_pnl={best_result.backtest_result.net_pnl:.2f}")
    print(f"Best params: {best_trial.params}")
    print(f"Report: {Path(config.output_dir) / 'tune_report.json'}")
    print(f"Exported best to: {config.output_dir}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    """Start HTTP API server for Crank Control."""
    import os
    import uvicorn
    host = args.host if args.host is not None else os.environ.get("MENTAT_HOST", "0.0.0.0")
    port = args.port if args.port is not None else int(os.environ.get("MENTAT_PORT", "8000"))
    uvicorn.run(
        "mentat.api:app",
        host=host,
        port=port,
        log_level="info",
    )
    return 0  # uvicorn.run blocks until shutdown


def _cmd_run_backtest_only(args: argparse.Namespace) -> int:
    """Run backtest from ONNX + feature config (no training)."""
    from mentat.backtest import run_backtest_onnx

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
            output_equity_curve_path=getattr(args, "output_equity_curve", None),
            buy_threshold=args.buy_threshold,
            sell_threshold=args.sell_threshold,
            latency_snapshots=args.latency_snapshots,
            starting_equity=args.starting_equity,
            slippage_bps=args.slippage_bps,
            taker_fee_bps=args.taker_fee_bps,
            size=args.size,
            position_size_mode=args.position_size_mode,
            position_fraction=args.position_fraction,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"Sharpe={result.sharpe_ratio:.4f} net_pnl={result.net_pnl:.2f} num_trades={result.num_trades}")
    if args.output:
        print(f"Wrote {args.output}")
    if getattr(args, "output_equity_curve", None):
        print(f"Wrote equity curve: {args.output_equity_curve}")
    return 0


def main() -> int:
    """Run the Mentat CLI. Returns 0 on success, 1 on error."""
    from mentat.log_config import configure_logging
    configure_logging()
    parser = argparse.ArgumentParser(
        description="Mentat — Research application for Crank. Run pipeline, list models, or run backtest-only.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Command (default: run pipeline)")
    # --- Pipeline (default) args: when no subcommand, we run pipeline ---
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
        "--data-paths",
        nargs="+",
        metavar="PATH",
        help="Multiple Parquet paths for multi-symbol run (concatenated; symbol from filename stem). Overrides --data.",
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
        "--model-version",
        default=None,
        metavar="VERSION",
        help="Optional version tag for export (e.g. semver or run id); written to short doc and manifest.",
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
        "--position-size-mode",
        choices=["fixed", "fixed_fraction"],
        default="fixed",
        help="Backtest position sizing: fixed size or fixed_fraction of equity (default: fixed).",
    )
    parser.add_argument(
        "--position-fraction",
        type=float,
        default=0.1,
        metavar="F",
        help="Fraction of equity per trade when --position-size-mode=fixed_fraction (default: 0.1).",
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
    parser.add_argument(
        "--write-data-manifest",
        action="store_true",
        help="Write data_manifest.json (paths, timestamp range, row count) for reproducibility.",
    )
    parser.add_argument(
        "--include-data-checksums",
        action="store_true",
        help="When --write-data-manifest, add file checksums (slower for large files).",
    )
    parser.add_argument(
        "--backtest-scenarios",
        metavar="NAMES",
        help="Comma-separated scenario names for stress-test (e.g. high_slippage,low_liquidity); results in short doc.",
    )
    parser.add_argument(
        "--cv-folds",
        type=int,
        default=None,
        metavar="N",
        help="Run walk-forward cross-validation with N folds; report val metric mean ± std in short doc.",
    )
    parser.add_argument(
        "--calibrate",
        action="store_true",
        help="Fit Platt scaling on validation set (classifier only); document A, B for Crank; thresholds apply to P(y=1).",
    )
    # Subcommands: list-models, run-backtest-only (no subcommand = run pipeline).
    subparsers.add_parser("list-models", help="List exported models (ONNX + config + doc) in output directory.")
    vp = subparsers.add_parser("validate-bundle", help="Validate a model bundle: ONNX + feature config + short doc exist and shapes/inference OK.")
    vp.add_argument("--model-name", metavar="NAME", help="Model base name (e.g. my_model); requires --output-dir.")
    vp.add_argument("--output-dir", type=Path, default=Path("models"), help="Directory containing the bundle (default: models).")
    vp.add_argument("--onnx", type=Path, help="Path to .onnx (alternative to --model-name).")
    vp.add_argument("--feature-config", type=Path, help="Path to feature_config.json (required with --onnx).")
    vp.add_argument("--short-doc", type=Path, help="Path to short_doc.md (optional; checked when using --model-name).")
    vp.add_argument("--target-opset", type=int, default=None, metavar="N", help="Require ONNX opset >= N (e.g. 14).")
    bup = subparsers.add_parser("bundle", help="Create a bundle (dir or ZIP) with ONNX + feature config + short doc.")
    bup.add_argument("--model-name", metavar="NAME", required=True, help="Model base name (e.g. my_model).")
    bup.add_argument("--output-dir", type=Path, default=Path("models"), help="Directory containing artifacts (default: models).")
    bup.add_argument("--out", type=Path, required=True, metavar="PATH", help="Output: directory path or .zip path.")
    bup.add_argument("--zip", action="store_true", help="Force output as ZIP (default: infer from --out suffix).")
    bp = subparsers.add_parser("run-backtest-only", help="Run backtest from ONNX + feature config (no training).")
    bp.add_argument("--data", type=Path, required=True, help="Parquet snapshot file")
    bp.add_argument("--onnx", type=Path, required=True, help="ONNX model file")
    bp.add_argument("--feature-config", type=Path, required=True, help="Feature config JSON")
    bp.add_argument("--output", type=Path, default=None, help="Write metrics JSON here")
    bp.add_argument("--output-equity-curve", type=Path, default=None, help="Write equity curve + trade_pnls to JSON")
    bp.add_argument("--buy-threshold", type=float, default=0.0)
    bp.add_argument("--sell-threshold", type=float, default=0.0)
    bp.add_argument("--latency-snapshots", type=int, default=0)
    bp.add_argument("--starting-equity", type=float, default=100_000.0)
    bp.add_argument("--slippage-bps", type=float, default=0.0)
    bp.add_argument("--taker-fee-bps", type=float, default=10.0)
    bp.add_argument("--size", type=float, default=1.0)
    bp.add_argument("--position-size-mode", choices=["fixed", "fixed_fraction"], default="fixed", help="Position sizing: fixed size or fixed_fraction of equity.")
    bp.add_argument("--position-fraction", type=float, default=0.1, help="Fraction of equity per trade when --position-size-mode=fixed_fraction.")

    tp = subparsers.add_parser("tune", help="Hyperparameter search (grid or random) over pipeline config.")
    tp.add_argument("--config", type=Path, required=True, help="Base pipeline TOML config.")
    tp.add_argument(
        "--grid",
        action="append",
        default=[],
        metavar="KEY=val1,val2,...",
        help="Grid values, e.g. C=0.1,1,10 or forward_n_steps=1,2 (repeat for multiple params).",
    )
    tp.add_argument(
        "--random",
        type=int,
        default=None,
        metavar="N",
        help="If set, sample N random combinations instead of full grid.",
    )
    tp.add_argument(
        "--metric",
        default="sharpe_ratio",
        choices=["sharpe_ratio", "net_pnl", "-max_drawdown"],
        help="Metric to maximize (default: sharpe_ratio).",
    )
    tp.add_argument("--output", type=Path, default=None, help="Output directory (default: from config).")
    tp.add_argument("--no-keep-trials", action="store_true", help="Remove trial_0, trial_1, ... after copying best.")

    sp = subparsers.add_parser("serve", help="Start HTTP API for Crank Control (health, models, backtest).")
    sp.add_argument("--host", default=None, metavar="HOST", help="Bind host (default: 0.0.0.0 or MENTAT_HOST).")
    sp.add_argument("--port", type=int, default=None, metavar="PORT", help="Bind port (default: 8000 or MENTAT_PORT).")

    args = parser.parse_args()

    if args.command == "list-models":
        return _cmd_list_models(Path(args.output))
    if args.command == "validate-bundle":
        return _cmd_validate_bundle(args)
    if args.command == "bundle":
        return _cmd_bundle(args)
    if args.command == "run-backtest-only":
        return _cmd_run_backtest_only(args)
    if args.command == "tune":
        return _cmd_tune(args)
    if args.command == "serve":
        return _cmd_serve(args)

    from mentat.pipeline import run_pipeline, PipelineConfig
    from mentat.pipeline.config_loader import load_config

    if args.config:
        config = load_config(Path(args.config))
        # Override with CLI flags when explicitly set (non-default or present)
        if getattr(args, "data_paths", None):
            config.data_paths = [Path(p) for p in args.data_paths]
            config.data_path = config.data_paths[0]
            config.from_directory = False
        elif args.data is not None:
            config.data_path = Path(args.data)
        if args.from_dir and not getattr(args, "data_paths", None):
            config.from_directory = True
        if args.output != "models":
            config.output_dir = Path(args.output)
        if args.model_name != "model":
            config.model_name = args.model_name
        if args.model_version is not None:
            config.model_version = args.model_version
        if getattr(args, "write_data_manifest", False):
            config.write_data_manifest = True
        if getattr(args, "include_data_checksums", False):
            config.include_data_checksums = True
        if getattr(args, "backtest_scenarios", None):
            config.backtest_scenarios = [s.strip() for s in args.backtest_scenarios.split(",") if s.strip()]
        if getattr(args, "cv_folds", None) is not None:
            config.cv_folds = args.cv_folds
        if getattr(args, "calibrate", False):
            config.calibrate = True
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
        if getattr(args, "position_size_mode", "fixed") != "fixed":
            config.position_size_mode = args.position_size_mode
        if getattr(args, "position_fraction", 0.1) != 0.1:
            config.position_fraction = args.position_fraction
        if args.features is not None:
            config.feature_names_override = [s.strip() for s in args.features.split(",") if s.strip()]
        if args.model_type != "classifier":
            config.model_type = args.model_type
        if args.alpha != 1.0:
            config.alpha = args.alpha
    else:
        data_paths = getattr(args, "data_paths", None)
        if data_paths:
            data_path = Path(data_paths[0])
            from_dir = False
        elif args.data is not None:
            data_path = Path(args.data)
            from_dir = args.from_dir
            data_paths = None
        else:
            parser.error("--data PATH or --data-paths P1 [P2 ...] is required when not using --config")
        config = PipelineConfig(
            data_path=data_path,
            from_directory=from_dir,
            data_paths=[Path(p) for p in data_paths] if data_paths else None,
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
            position_size_mode=getattr(args, "position_size_mode", "fixed"),
            position_fraction=getattr(args, "position_fraction", 0.1),
            feature_names_override=([s.strip() for s in args.features.split(",") if s.strip()] if args.features else None),
            model_type=args.model_type,
            alpha=args.alpha,
            model_version=args.model_version,
            write_data_manifest=getattr(args, "write_data_manifest", False),
            include_data_checksums=getattr(args, "include_data_checksums", False),
            backtest_scenarios=[s.strip() for s in args.backtest_scenarios.split(",") if s.strip()] if getattr(args, "backtest_scenarios", None) else None,
            cv_folds=getattr(args, "cv_folds", None),
            calibrate=getattr(args, "calibrate", False),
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
