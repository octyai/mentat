# CLI entry point: run pipeline, list models, or run backtest-only from the command line.

from __future__ import annotations

import argparse
import json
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


def _cmd_migration(args: argparse.Namespace) -> int:
    """Handle migration subcommands: scan, aliases."""
    import json as _json

    from mentat.log_config import configure_logging
    configure_logging()

    sub = getattr(args, "migration_command", None)
    if not sub:
        print("Usage: mentat migration {scan,aliases} [OPTIONS]", file=sys.stderr)
        return 1

    if sub == "scan":
        from mentat.polymarket.migration_tracker import MigrationTracker

        tracker = MigrationTracker()
        addr = args.address.lower()
        print(f"Scanning {addr}...")

        if args.fleet:
            result = tracker.scan_fleet(
                addr,
                portfolio_usd=args.portfolio_usd,
                max_depth=args.max_depth,
            )
            if args.json_output:
                print(_json.dumps(result.to_dict(), indent=2))
            else:
                print(f"\nFleet: {addr[:12]}...")
                print(f"  Members: {len(result.members)} ({result.active_members} active)")
                print(f"  Total transferred: ${result.total_transferred_usd:,.0f}")
                print(f"  Fleet value: ${result.total_fleet_value_usd:,.0f}")
                for m in result.members:
                    print(
                        f"  → {m.destination_address[:12]}... "
                        f"rel={m.relation.value} conf={m.confidence:.2f} "
                        f"${m.total_transferred_usd:,.0f} "
                        f"({'trading' if m.destination_has_trades else 'idle'})"
                    )
        else:
            result = tracker.scan_leader(
                addr,
                portfolio_usd=args.portfolio_usd,
            )
            if args.json_output:
                print(_json.dumps(result.to_dict(), indent=2))
            else:
                print(f"\nScan complete in {result.duration_secs:.1f}s")
                print(f"  Transfers found: {result.transfers_found}")
                print(f"  Candidates: {len(result.candidates)}")
                for c in result.candidates:
                    print(
                        f"  → {c.destination_address[:12]}... "
                        f"rel={c.relation.value} conf={c.confidence:.2f} "
                        f"${c.total_transferred_usd:,.0f} "
                        f"hop={c.hop_depth} "
                        f"({'trading' if c.destination_has_trades else 'idle'})"
                    )
                if result.error:
                    print(f"  Warning: {result.error}", file=sys.stderr)
        return 0

    if sub == "aliases":
        from mentat.polymarket.migration_tracker import MigrationDB

        try:
            from mentat.db.backend import DatabaseBackend
            backend = DatabaseBackend()
            db = MigrationDB(backend)
        except Exception as e:
            print(f"Database unavailable: {e}", file=sys.stderr)
            return 1

        addr = args.address.lower()
        aliases = db.get_aliases(addr)
        if args.json_output:
            print(_json.dumps([a.to_dict() for a in aliases], indent=2))
        else:
            if not aliases:
                print(f"No known aliases for {addr}")
            else:
                print(f"Aliases for {addr[:12]}...:")
                for a in aliases:
                    print(
                        f"  → {a.destination_address[:12]}... "
                        f"rel={a.relation.value} conf={a.confidence:.2f} "
                        f"${a.total_transferred_usd:,.0f}"
                    )
        return 0

    print(f"Unknown migration subcommand: {sub}", file=sys.stderr)
    return 1


def _cmd_serve(args: argparse.Namespace) -> int:
    """Start HTTP API server for Crank Control."""
    import os

    # Load .env from cwd (or MENTAT_BASE_DIR) so copying examples/mentat-serve.env to .env works.
    try:
        from dotenv import load_dotenv
        base = os.environ.get("MENTAT_BASE_DIR")
        if base:
            load_dotenv(os.path.join(base, ".env"))
        load_dotenv()  # cwd .env
    except ImportError:
        pass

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
            slippage_ticks=args.slippage_ticks,
            taker_fee_rate=args.taker_fee_rate,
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


def _cmd_extract_regimes(args: argparse.Namespace) -> int:
    """Extract regimes (episodes, distributions, transition matrices) from data + config."""
    from mentat.features.indicators import feature_pipeline
    from mentat.labeling.regimes import RegimeEvaluator
    from mentat.export.regimes import export_regime_artifacts
    import pandas as pd

    try:
        if args.data.is_dir():
            files = list(args.data.glob("*.parquet"))
            if not files:
                print(f"Error: No parquet files found in directory {args.data}", file=sys.stderr)
                return 1
            dfs = [pd.read_parquet(f) for f in sorted(files)]
            df = pd.concat(dfs)
        else:
            if not args.data.is_file():
                print(f"Error: data file not found: {args.data}", file=sys.stderr)
                return 1
            df = pd.read_parquet(args.data)

        # Basic sort
        if 'timestamp' in df.columns:
            df = df.sort_values('timestamp')

        print("Computing feature pipeline...")
        df = feature_pipeline(df, is_daily=args.is_daily)

        print("Evaluating regime definitions...")
        evaluator = RegimeEvaluator(str(args.definitions))
        labeled_df = evaluator.label_dataframe(df)

        print(f"Exporting artifacts to {args.output_dir}...")
        export_regime_artifacts(labeled_df, is_daily=args.is_daily, output_dir=str(args.output_dir))

        print("Extraction complete.")
        return 0
    except Exception as e:
        print(f"Error extracting regimes: {e}", file=sys.stderr)
        return 1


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
        "--append-paths",
        nargs="+",
        metavar="PATH",
        help="Additional Parquet paths to append to base data (incremental/walk-forward); combined and sorted by timestamp.",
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
        "--slippage-ticks",
        type=float,
        default=0.0,
        metavar="TICKS",
        help="Backtest slippage in ticks/cents (default 0).",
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
        "--feature-sets",
        metavar="SETS",
        help="Comma-separated named feature sets (e.g. default,imbalance,spread). Overrides --features when set.",
    )
    parser.add_argument(
        "--window-length",
        type=int,
        default=1,
        metavar="N",
        help="Number of snapshots per feature vector (1=point-in-time; >1 adds e.g. imbalance_rolling_mean). Default 1.",
    )
    parser.add_argument(
        "--model-type",
        choices=["classifier", "regressor"],
        default="classifier",
        help="Train classifier (direction label) or regressor (forward return as target; default: classifier).",
    )
    parser.add_argument(
        "--estimator",
        choices=["logistic", "ridge", "random_forest", "mlp"],
        default=None,
        metavar="NAME",
        help="Model estimator: classifier uses logistic|random_forest|mlp; regressor uses ridge|random_forest|mlp (default: logistic / ridge).",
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
    parser.add_argument(
        "--per-symbol-backtest",
        action="store_true",
        help="Run backtest per symbol when test set has 'symbol' column; add Per-symbol backtest section to short doc.",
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
    bp.add_argument("--slippage-ticks", type=float, default=0.0)
    bp.add_argument("--taker-fee-rate", type=float, default=0.02)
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

    # Subcommand for evaluation harness
    eval_parser = subparsers.add_parser("evaluate-regimes", help="Run regime evaluation harness (metrics, stability, economic impact).")
    eval_parser.add_argument("--data", type=Path, required=True, help="Parquet file or directory to process.")
    eval_parser.add_argument("--definitions", type=Path, required=True, help="Path to regime_definitions.json configuration.")
    eval_parser.add_argument("--output-dir", type=Path, default=Path("models"), help="Output directory for evaluation report.")
    eval_parser.add_argument("--is-daily", action="store_true", help="Set if input data is daily timeframe.")

    # Run convexity validation bundle
    cx_parser = subparsers.add_parser("run-convexity", help="Run convexity validation and produce a validated bundle.")
    cx_parser.add_argument("--strategy-returns", type=Path, required=True, help="JSON file with strategy returns array.")
    cx_parser.add_argument("--benchmark-returns", type=Path, required=True, help="JSON file with benchmark returns array.")
    cx_parser.add_argument("--output", type=Path, default=Path("artifacts/convexity"), help="Output bundle directory.")
    cx_parser.add_argument("--crisis-threshold", type=float, default=-0.05, help="Crisis window threshold (default -0.05).")
    cx_parser.add_argument("--crisis-window-size", type=int, default=20, help="Crisis window size (default 20).")
    cx_parser.add_argument("--name", default=None, help="Bundle name.")

    # Run ruin simulation bundle
    ru_parser = subparsers.add_parser("run-ruin", help="Run risk-of-ruin simulation and produce a validated bundle.")
    ru_parser.add_argument("--trade-pnls", type=Path, required=True, help="JSON file with trade PnL array.")
    ru_parser.add_argument("--output", type=Path, default=Path("artifacts/ruin"), help="Output bundle directory.")
    ru_parser.add_argument("--starting-equity", type=float, default=100_000.0, help="Starting equity.")
    ru_parser.add_argument("--n-runs", type=int, default=1000, help="Bootstrap runs per fraction.")
    ru_parser.add_argument("--block-length", type=int, default=5, help="Block bootstrap block length.")
    ru_parser.add_argument("--ruin-threshold", type=float, default=0.5, help="Ruin threshold (fraction of equity; default 0.5).")
    ru_parser.add_argument("--name", default=None, help="Bundle name.")
    ru_parser.add_argument("--seed", type=int, default=42, help="Random seed.")

    # Run feature importance bundle
    fi_parser = subparsers.add_parser("run-feature-importance", help="Run feature importance analysis and produce a validated bundle.")
    fi_parser.add_argument("--data", type=Path, required=True, help="Parquet file or directory.")
    fi_parser.add_argument("--output", type=Path, default=Path("artifacts/feature_importance"), help="Output bundle directory.")
    fi_parser.add_argument("--model-type", choices=["classifier", "regressor"], default="classifier")
    fi_parser.add_argument("--estimator", default="logistic", help="Model estimator (logistic, ridge, random_forest).")
    fi_parser.add_argument("--n-folds", type=int, default=5, help="Number of walk-forward folds.")
    fi_parser.add_argument("--top-k", type=int, default=10, help="Top-k features to report.")
    fi_parser.add_argument("--regime-definitions", type=Path, default=None, help="Optional regime_definitions.json for per-regime importance.")
    fi_parser.add_argument("--is-daily", action="store_true", help="Set if data is daily (for regime labeling).")
    fi_parser.add_argument("--name", default=None, help="Bundle name.")
    fi_parser.add_argument("--features", metavar="NAMES", help="Comma-separated feature subset.")

    # Run regime analytics bundle
    rr_parser = subparsers.add_parser("run-regime", help="Run regime analytics pipeline and produce a validated bundle.")
    rr_parser.add_argument("--data", type=Path, required=True, help="Parquet file or directory.")
    rr_parser.add_argument("--definitions", type=Path, required=True, help="Path to regime_definitions.json.")
    rr_parser.add_argument("--output", type=Path, default=Path("artifacts/regime"), help="Output bundle directory (default: artifacts/regime).")
    rr_parser.add_argument("--is-daily", action="store_true", help="Set if input data is daily timeframe.")
    rr_parser.add_argument("--name", default=None, help="Bundle name (default: regime_<data_stem>).")

    # Run vol-transition forecast bundle
    vt_parser = subparsers.add_parser("run-vol-transition", help="Train vol transition model and produce a validated bundle.")
    vt_parser.add_argument("--data", type=Path, required=True, help="Parquet file or directory with regime_id column and features.")
    vt_parser.add_argument("--output", type=Path, default=Path("artifacts/vol_transition"), help="Output bundle directory.")
    vt_parser.add_argument("--estimator", choices=["logistic", "random_forest"], default="logistic", help="Estimator for transition model.")
    vt_parser.add_argument("--feature-cols", metavar="NAMES", help="Comma-separated feature column names (default: auto-detect numeric cols).")
    vt_parser.add_argument("--regime-col", default="regime_id", help="Column name for regime IDs (default: regime_id).")
    vt_parser.add_argument("--name", default=None, help="Bundle name.")
    vt_parser.add_argument("--seed", type=int, default=42, help="Random seed.")

    # Run cross-venue evaluation bundle
    xv_parser = subparsers.add_parser("run-cross-venue", help="Run cross-venue evaluation and produce a validated bundle.")
    xv_parser.add_argument("--predictions", type=Path, required=True, help="JSON file with predictions array.")
    xv_parser.add_argument("--prices", type=Path, required=True, help="JSON file with prices array.")
    xv_parser.add_argument("--venues", type=Path, required=True, help="JSON file with venues array [{name, taker_fee_rate, maker_fee_rate, latency_ms}].")
    xv_parser.add_argument("--output", type=Path, default=Path("artifacts/cross_venue"), help="Output bundle directory.")
    xv_parser.add_argument("--max-staleness", type=int, default=10, help="Max staleness steps for sensitivity sweep.")
    xv_parser.add_argument("--name", default=None, help="Bundle name.")

    # Build deployable strategy artifact
    sa_parser = subparsers.add_parser("run-strategy-artifact", help="Full pipeline: inference → rules → validation → deployable strategy artifact.")
    sa_parser.add_argument("--trades", type=Path, required=True, help="Trade data file (CSV, JSON, or Parquet).")
    sa_parser.add_argument("--output", type=Path, default=Path("artifacts/strategy_artifact"), help="Output bundle directory.")
    sa_parser.add_argument("--spot-prices", type=Path, default=None, help="Optional JSON file with spot prices array.")
    sa_parser.add_argument("--spot-timestamps", type=Path, default=None, help="Optional JSON file with spot timestamps (ms) array.")
    sa_parser.add_argument("--alpha", type=float, default=0.05, help="Significance threshold (default 0.05).")
    sa_parser.add_argument("--n-folds", type=int, default=5, help="Walk-forward folds.")
    sa_parser.add_argument("--min-confidence", type=float, default=0.6, help="Min rule confidence for spec.")
    sa_parser.add_argument("--max-rules", type=int, default=5, help="Max rules in strategy spec.")
    sa_parser.add_argument("--name", default=None, help="Bundle name.")
    sa_parser.add_argument("--seed", type=int, default=42, help="Random seed.")

    # Run Polymarket edge bundle
    pm_parser = subparsers.add_parser("run-polymarket-edge", help="Run Polymarket fair value + edge analysis and produce a validated bundle.")
    pm_parser.add_argument("--trades", type=Path, required=True, help="Trade data file (CSV, JSON, or Parquet).")
    pm_parser.add_argument("--output", type=Path, default=Path("artifacts/polymarket_edge"), help="Output bundle directory.")
    pm_parser.add_argument("--market-meta", type=Path, default=None, help="JSON file with market metadata (strike, expiry_ts_ms, fee_rate).")
    pm_parser.add_argument("--spot-prices", type=Path, default=None, help="Optional JSON file with spot prices array.")
    pm_parser.add_argument("--spot-timestamps", type=Path, default=None, help="Optional JSON file with spot timestamps (ms) array.")
    pm_parser.add_argument("--strike", type=float, default=None, help="Strike price (alternative to --market-meta).")
    pm_parser.add_argument("--expiry-ts-ms", type=int, default=None, help="Expiry timestamp in ms (alternative to --market-meta).")
    pm_parser.add_argument("--fee-rate", type=float, default=0.02, help="Taker fee rate (default 0.02).")
    pm_parser.add_argument("--settlement-rule", choices=["above", "below"], default="above", help="Settlement rule (default: above).")
    pm_parser.add_argument("--name", default=None, help="Bundle name.")
    pm_parser.add_argument("--seed", type=int, default=42, help="Random seed.")

    # Run strategy inference bundle
    si_parser = subparsers.add_parser("run-inference", help="Run strategy inference hypothesis suite on account trade data.")
    si_parser.add_argument("--trades", type=Path, required=True, help="Trade data file (CSV, JSON, or Parquet).")
    si_parser.add_argument("--output", type=Path, default=Path("artifacts/strategy_inference"), help="Output bundle directory.")
    si_parser.add_argument("--spot-prices", type=Path, default=None, help="Optional JSON file with spot prices array.")
    si_parser.add_argument("--spot-timestamps", type=Path, default=None, help="Optional JSON file with spot timestamps (ms) array.")
    si_parser.add_argument("--alpha", type=float, default=0.05, help="Significance threshold (default 0.05).")
    si_parser.add_argument("--name", default=None, help="Bundle name.")

    # Validate an artifact bundle (any type)
    va_parser = subparsers.add_parser("validate-artifact", help="Validate an artifact bundle directory (bundle.json, report.md, required files).")
    va_parser.add_argument("path", type=Path, help="Path to the bundle directory to validate.")

    cr_parser = subparsers.add_parser("crawl", help="Run Polymarket leader discovery crawler (scan leaderboard, score, publish to Dragonfly).")
    cr_parser.add_argument("--dry-run", action="store_true", help="Run without publishing results to Dragonfly.")
    cr_parser.add_argument("--max-candidates", type=int, default=None, help="Override max candidates per cycle.")
    cr_parser.add_argument("--categories", type=str, default=None, help="Comma-separated leaderboard categories (e.g. CRYPTO,OVERALL).")

    # Migration tracking — on-chain fund tracing for leader alias/fleet detection
    mig_parser = subparsers.add_parser("migration", help="Leader wallet migration tracking and alias detection.")
    mig_sub = mig_parser.add_subparsers(dest="migration_command", help="Migration subcommand")
    scan_parser = mig_sub.add_parser("scan", help="Scan a leader wallet for fund migrations.")
    scan_parser.add_argument("address", help="Leader wallet address (0x...).")
    scan_parser.add_argument("--portfolio-usd", type=float, default=None, help="Known portfolio value for confidence scoring.")
    scan_parser.add_argument("--fleet", action="store_true", help="Enable recursive fleet detection (multi-hop, fan-out).")
    scan_parser.add_argument("--max-depth", type=int, default=3, help="Max hop depth for fleet scan (default: 3).")
    scan_parser.add_argument("--json", action="store_true", dest="json_output", help="Output raw JSON instead of formatted text.")

    aliases_parser = mig_sub.add_parser("aliases", help="List known aliases for a leader address.")
    aliases_parser.add_argument("address", help="Leader wallet address (0x...).")
    aliases_parser.add_argument("--json", action="store_true", dest="json_output", help="Output raw JSON.")

    args = parser.parse_args()

    # Import for evaluation harness
    from mentat.evaluation.harness import run_evaluation

    # Existing command handling continues...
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
    if args.command == "extract-regimes":
        return _cmd_extract_regimes(args)
    if args.command == "run-convexity":
        from mentat.backtest.convexity import build_convexity_bundle
        try:
            s_data = json.loads(args.strategy_returns.read_text())
            b_data = json.loads(args.benchmark_returns.read_text())
            if isinstance(s_data, dict):
                s_data = s_data.get("returns", [])
            if isinstance(b_data, dict):
                b_data = b_data.get("returns", [])
            bundle_path = build_convexity_bundle(
                strategy_returns=s_data,
                benchmark_returns=b_data,
                output_dir=args.output,
                crisis_threshold=args.crisis_threshold,
                crisis_window_size=args.crisis_window_size,
                name=args.name,
            )
            print(f"Convexity bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-ruin":
        from mentat.backtest.ruin import build_ruin_bundle
        try:
            pnls_data = json.loads(args.trade_pnls.read_text())
            if isinstance(pnls_data, dict):
                pnls_data = pnls_data.get("trade_pnls", pnls_data.get("pnls", []))
            bundle_path = build_ruin_bundle(
                trade_pnls=pnls_data,
                output_dir=args.output,
                starting_equity=args.starting_equity,
                n_runs=args.n_runs,
                block_length=args.block_length,
                ruin_threshold=args.ruin_threshold,
                name=args.name,
                seed=args.seed,
            )
            print(f"Ruin bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-feature-importance":
        from mentat.features.importance import build_feature_importance_bundle
        feature_override = None
        if getattr(args, "features", None):
            feature_override = [s.strip() for s in args.features.split(",") if s.strip()]
        try:
            bundle_path = build_feature_importance_bundle(
                data_path=args.data,
                output_dir=args.output,
                feature_names_override=feature_override,
                model_type=args.model_type,
                estimator=args.estimator,
                n_folds=args.n_folds,
                top_k=args.top_k,
                regime_definitions_path=getattr(args, "regime_definitions", None),
                is_daily=args.is_daily,
                name=args.name,
            )
            print(f"Feature importance bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-regime":
        from mentat.export.regimes import build_regime_bundle
        try:
            bundle_path = build_regime_bundle(
                data_path=args.data,
                definitions_path=args.definitions,
                output_dir=args.output,
                is_daily=args.is_daily,
                name=args.name,
            )
            print(f"Regime bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-vol-transition":
        import pandas as pd
        from mentat.backtest.vol_transition import build_vol_transition_bundle
        try:
            if args.data.is_dir():
                files = sorted(args.data.glob("*.parquet"))
                if not files:
                    print(f"Error: no parquet files in {args.data}", file=sys.stderr)
                    return 1
                df = pd.concat([pd.read_parquet(f) for f in files])
            else:
                df = pd.read_parquet(args.data)
            regime_col = args.regime_col
            if regime_col not in df.columns:
                print(f"Error: column '{regime_col}' not found in data", file=sys.stderr)
                return 1
            regime_ids = df[regime_col].values.astype(float)
            if getattr(args, "feature_cols", None):
                feat_names = [s.strip() for s in args.feature_cols.split(",") if s.strip()]
            else:
                feat_names = [c for c in df.select_dtypes(include="number").columns if c != regime_col]
            features = df[feat_names].values
            bundle_path = build_vol_transition_bundle(
                regime_ids=regime_ids,
                features=features,
                feature_names=feat_names,
                output_dir=args.output,
                estimator=args.estimator,
                name=args.name,
                random_state=args.seed,
            )
            print(f"Vol transition bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-cross-venue":
        from mentat.backtest.cross_venue import build_cross_venue_bundle
        try:
            preds_data = json.loads(args.predictions.read_text())
            prices_data = json.loads(args.prices.read_text())
            venues_data = json.loads(args.venues.read_text())
            if isinstance(preds_data, dict):
                preds_data = preds_data.get("predictions", [])
            if isinstance(prices_data, dict):
                prices_data = prices_data.get("prices", [])
            if isinstance(venues_data, dict):
                venues_data = venues_data.get("venues", [])
            bundle_path = build_cross_venue_bundle(
                predictions=preds_data,
                prices=prices_data,
                venues=venues_data,
                output_dir=args.output,
                max_staleness=args.max_staleness,
                name=args.name,
            )
            print(f"Cross-venue bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-strategy-artifact":
        from mentat.inference.artifact import build_strategy_artifact_bundle
        try:
            spot_prices = None
            spot_timestamps = None
            if args.spot_prices is not None:
                sp_data = json.loads(args.spot_prices.read_text())
                spot_prices = sp_data if isinstance(sp_data, list) else sp_data.get("prices", [])
            if args.spot_timestamps is not None:
                st_data = json.loads(args.spot_timestamps.read_text())
                spot_timestamps = st_data if isinstance(st_data, list) else st_data.get("timestamps", [])
            bundle_path = build_strategy_artifact_bundle(
                trade_data_path=args.trades,
                output_dir=args.output,
                spot_prices=spot_prices,
                spot_timestamps=spot_timestamps,
                name=args.name,
                alpha=args.alpha,
                n_folds=args.n_folds,
                min_confidence=args.min_confidence,
                max_rules=args.max_rules,
                random_state=args.seed,
            )
            print(f"Strategy artifact bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-polymarket-edge":
        from mentat.polymarket.bundle import build_polymarket_bundle
        try:
            spot_prices = None
            spot_timestamps = None
            if args.spot_prices is not None:
                sp_data = json.loads(args.spot_prices.read_text())
                spot_prices = sp_data if isinstance(sp_data, list) else sp_data.get("prices", [])
            if args.spot_timestamps is not None:
                st_data = json.loads(args.spot_timestamps.read_text())
                spot_timestamps = st_data if isinstance(st_data, list) else st_data.get("timestamps", [])
            market_meta_path = args.market_meta
            if market_meta_path is not None:
                market_meta_data = json.loads(market_meta_path.read_text())
            else:
                market_meta_data = None
            bundle_path = build_polymarket_bundle(
                trade_data_path=args.trades,
                output_dir=args.output,
                market_meta_path=market_meta_data,
                spot_prices=spot_prices,
                spot_timestamps=spot_timestamps,
                strike=args.strike,
                expiry_ts_ms=args.expiry_ts_ms,
                fee_rate=args.fee_rate,
                settlement_rule=args.settlement_rule,
                name=args.name,
                random_state=args.seed,
            )
            print(f"Polymarket edge bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "run-inference":
        from mentat.inference.bundle import build_strategy_inference_bundle
        try:
            spot_prices = None
            spot_timestamps = None
            if args.spot_prices is not None:
                sp_data = json.loads(args.spot_prices.read_text())
                spot_prices = sp_data if isinstance(sp_data, list) else sp_data.get("prices", [])
            if args.spot_timestamps is not None:
                st_data = json.loads(args.spot_timestamps.read_text())
                spot_timestamps = st_data if isinstance(st_data, list) else st_data.get("timestamps", [])
            bundle_path = build_strategy_inference_bundle(
                trade_data_path=args.trades,
                output_dir=args.output,
                spot_prices=spot_prices,
                spot_timestamps=spot_timestamps,
                name=args.name,
                alpha=args.alpha,
            )
            print(f"Strategy inference bundle written and validated: {bundle_path}")
            return 0
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
    if args.command == "crawl":
        from mentat.polymarket.crawler import publish_result, run_crawler
        from mentat.polymarket.crawler_config import CrawlerConfig
        from mentat.log_config import configure_logging
        configure_logging()
        cfg = CrawlerConfig.from_env()
        if args.max_candidates is not None:
            cfg.max_candidates_per_cycle = args.max_candidates
        if args.categories is not None:
            cfg.leaderboard_categories = [c.strip() for c in args.categories.split(",")]
        result = run_crawler(cfg)
        for i, c in enumerate(result.candidates[:10]):
            print(
                f"  #{i + 1} {c.wallet[:12]} ({c.handle or '—'}) "
                f"pnl=${c.pnl_usd:.0f} wr={c.win_rate * 100:.0f}% "
                f"grade={c.quality_grade} rec={c.recommendation}"
            )
        if not args.dry_run:
            ok = publish_result(result, cfg)
            if ok:
                print(f"Published {len(result.candidates)} candidates to Dragonfly.")
            else:
                print("WARNING: Dragonfly not available — results NOT published.", file=__import__('sys').stderr)
        else:
            print(f"Dry run: {len(result.candidates)} candidates (not published).")
        return 0
    if args.command == "migration":
        return _cmd_migration(args)
    if args.command == "validate-artifact":
        from mentat.export.bundle_validator import BundleValidationError, validate_bundle
        try:
            bundle = validate_bundle(args.path)
            print(f"Valid {bundle.bundle_type.value} bundle: {bundle.name}")
            print(f"  created_at: {bundle.created_at}")
            print(f"  files: {len(bundle.files)}")
            if bundle.metadata_hash:
                print(f"  metadata_hash: {bundle.metadata_hash[:16]}...")
            return 0
        except BundleValidationError as e:
            print(f"Validation failed: {e}", file=sys.stderr)
            return 1
    if args.command == "evaluate-regimes":
        # Run evaluation harness
        args_dict = args
        # Convert Path objects to strings for the harness
        data_path = str(args_dict.data)
        definitions_path = str(args_dict.definitions)
        output_dir = str(args_dict.output_dir)
        is_daily = getattr(args_dict, "is_daily", False)
        report = run_evaluation(data_path, definitions_path, output_dir, is_daily=is_daily)
        print(f"Evaluation report written to {output_dir}/evaluation_report.json")
        print(report)
        return 0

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
        if getattr(args, "append_paths", None):
            config.append_paths = [Path(p) for p in args.append_paths]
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
        if getattr(args, "per_symbol_backtest", False):
            config.per_symbol_backtest = True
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
        if args.slippage_ticks != 0.0:
            config.slippage_ticks = args.slippage_ticks
        if args.starting_equity != 100_000.0:
            config.starting_equity = args.starting_equity
        if getattr(args, "position_size_mode", "fixed") != "fixed":
            config.position_size_mode = args.position_size_mode
        if getattr(args, "position_fraction", 0.1) != 0.1:
            config.position_fraction = args.position_fraction
        if args.features is not None:
            config.feature_names_override = [s.strip() for s in args.features.split(",") if s.strip()]
        if getattr(args, "feature_sets", None) is not None:
            config.feature_sets = [s.strip() for s in args.feature_sets.split(",") if s.strip()]
        if getattr(args, "window_length", 1) != 1:
            config.window_length = args.window_length
        if args.model_type != "classifier":
            config.model_type = args.model_type
        if getattr(args, "estimator", None) is not None:
            config.estimator = args.estimator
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
            append_paths=[Path(p) for p in getattr(args, "append_paths", [])] if getattr(args, "append_paths", None) else None,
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
            slippage_ticks=args.slippage_ticks,
            starting_equity=args.starting_equity,
            position_size_mode=getattr(args, "position_size_mode", "fixed"),
            position_fraction=getattr(args, "position_fraction", 0.1),
            feature_names_override=([s.strip() for s in args.features.split(",") if s.strip()] if args.features else None),
            feature_sets=([s.strip() for s in args.feature_sets.split(",") if s.strip()] if getattr(args, "feature_sets", None) else None),
            window_length=getattr(args, "window_length", 1),
            model_type=args.model_type,
            estimator=args.estimator if getattr(args, "estimator", None) is not None else ("ridge" if args.model_type == "regressor" else "logistic"),
            alpha=args.alpha,
            model_version=args.model_version,
            write_data_manifest=getattr(args, "write_data_manifest", False),
            include_data_checksums=getattr(args, "include_data_checksums", False),
            backtest_scenarios=[s.strip() for s in args.backtest_scenarios.split(",") if s.strip()] if getattr(args, "backtest_scenarios", None) else None,
            cv_folds=getattr(args, "cv_folds", None),
            calibrate=getattr(args, "calibrate", False),
            per_symbol_backtest=getattr(args, "per_symbol_backtest", False),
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
