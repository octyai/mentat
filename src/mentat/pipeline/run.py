# End-to-end pipeline: load Parquet -> features -> label -> split -> train -> backtest -> export.
# Produces ONNX + feature config + short doc for Crank.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

from mentat.backtest import run_backtest, BacktestConfig, BacktestResult
from mentat.export import export_sklearn_to_onnx, write_short_doc
from mentat.export.onnx_export import ModelDoc
from mentat.features import compute_feature_importance, export_feature_config, feature_names
from mentat.features.pipeline import compute_features_batch, resolve_feature_names
from mentat.labeling import compute_forward_returns, label_direction, time_split, walk_forward_splits
from mentat.labeling.labels import minimum_samples_ok
from mentat.loaders import load_snapshots, load_snapshots_from_directory, load_snapshots_from_paths
from mentat.training import train_classifier, train_regressor, TrainResult
from mentat.training.calibration import apply_platt, fit_platt


@dataclass
class PipelineConfig:
    """Configuration for the end-to-end pipeline."""

    # Data
    data_path: str | Path
    from_directory: bool = False
    data_paths: Optional[list[str | Path]] = None  # If set, load and concatenate these paths (multi-symbol); adds 'symbol' from filename stem.
    append_paths: Optional[list[str | Path]] = None  # If set, load and append to base data (incremental/walk-forward); combined df is sorted by timestamp.
    time_min_ms: Optional[int] = None
    time_max_ms: Optional[int] = None
    symbol: Optional[str] = None

    # Labeling
    forward_n_steps: int = 1
    label_threshold: float = 0.0

    # Split & labeling quality
    train_ratio: float = 0.7
    val_ratio: float = 0.15
    test_ratio: float = 0.15
    min_train: int = 100
    min_val: int = 20
    min_test: int = 20
    min_samples_per_class: Optional[int] = None  # If set, require at least this many labels per class (1/-1) or raise.

    # Training
    model_type: Literal["classifier", "regressor"] = "classifier"  # Regressor uses forward return as y.
    estimator: Literal["logistic", "ridge", "random_forest", "mlp"] = "logistic"  # classifier: logistic|random_forest|mlp; regressor: ridge|random_forest|mlp
    scale: bool = True
    C: float = 1.0
    max_iter: int = 1000
    random_state: int = 42
    alpha: float = 1.0  # Ridge regularization when model_type == "regressor"
    n_estimators: int = 100  # Random forest trees
    max_depth: Optional[int] = None  # Random forest max depth (None = no limit)
    hidden_layer_sizes: tuple[int, ...] = (64, 32)  # MLP hidden layers
    mlp_max_iter: int = 200  # MLP max iterations

    # Backtest
    buy_threshold: float = 0.0
    sell_threshold: float = 0.0
    backtest_size: float = 1.0
    position_size_mode: Literal["fixed", "fixed_fraction"] = "fixed"
    position_fraction: float = 0.1  # Used when position_size_mode == "fixed_fraction".
    taker_fee_rate: float = 0.02
    slippage_ticks: float = 0.0
    starting_equity: float = 100_000.0
    latency_snapshots: int = 0  # Fill N snapshots after signal (0 = same bar; Crank parity).

    # Backtest validation gate (optional): skip export if backtest fails thresholds.
    min_sharpe_for_export: Optional[float] = None  # e.g. 0.5; if set, require backtest Sharpe >= this.
    max_drawdown_pct_for_export: Optional[float] = None  # e.g. 20.0 = 20% max DD allowed; if set, require DD% <= this.
    # Optional stress-test scenarios: run backtest with preset params (e.g. high_slippage) and report in short doc.
    backtest_scenarios: Optional[list[str]] = None  # e.g. ["high_slippage", "low_liquidity"]; see backtest.scenarios.BACKTEST_SCENARIOS.
    # Optional cross-validation: walk-forward folds, aggregate val metrics; report mean ± std in short doc.
    cv_folds: Optional[int] = None  # e.g. 5; when set, run walk_forward_splits and aggregate val metrics.
    # Optional probability calibration (classifier only): Platt scaling on validation set; document A, B for Crank.
    calibrate: bool = False  # When True, fit Platt (A, B) on val; backtest and short doc use calibrated score P(y=1).
    # Optional per-symbol backtest: when test set has 'symbol' column, run backtest per symbol and report in short doc.
    per_symbol_backtest: bool = False  # When True and "symbol" in test_df, run backtest per symbol; add Per-symbol backtest section.

    # Features: if set, use this subset (order preserved) for train/backtest/export; must be subset of default feature_names().
    feature_names_override: Optional[list[str]] = None
    # Pluggable feature sets: if set, resolve to ordered list (e.g. ["default"] or ["imbalance", "spread"]); takes precedence over feature_names_override.
    feature_sets: Optional[list[str]] = None
    # Window length for feature vector (1 = point-in-time; >1 adds windowed features e.g. imbalance_rolling_mean).
    window_length: int = 1  # Crank FeaturePipe must use same buffer size.

    # Export
    output_dir: str | Path = "models"
    model_name: str = "model"
    model_version: Optional[str] = None  # Optional version tag (semver or run id) for registry and short doc.
    labeling_rule_doc: str = "Forward return over N snapshots; direction label (1 / -1) with threshold."
    write_data_manifest: bool = False  # If True, write data_manifest.json (paths, timestamp range, row count) for reproducibility.
    include_data_checksums: bool = False  # If True and write_data_manifest, add file checksums (slower).

    # Phase 18C: Research features appended to feature vector before ONNX inference.
    research_features_entity_id: Optional[str] = None  # e.g. "polymarket"; when set, include research_features section in feature config.


@dataclass
class PipelineResult:
    """Result of running the pipeline; includes all artifacts and metrics."""

    train_result: TrainResult
    backtest_result: BacktestResult
    test_time_range: tuple[int, int]
    onnx_path: Path
    feature_config_path: Path
    short_doc_path: Path
    model_doc: ModelDoc


def run_pipeline(config: PipelineConfig) -> PipelineResult:
    """Run the full pipeline: load -> features -> label -> split -> train -> backtest -> export.

    Reads data from config.data_path (file or directory), splits by time, trains a classifier,
    runs backtest on the test set, and writes ONNX + feature config + short doc to config.output_dir.

    Args:
        config: PipelineConfig with data path, labeling/split/training/backtest/export options.

    Returns:
        PipelineResult with train/backtest results and paths to emitted artifacts.

    Raises:
        ValueError: If data is too small for the requested splits or no valid labels.
    """
    logger.info(
        "pipeline start model=%s estimator=%s model_type=%s",
        config.model_name, config.estimator, config.model_type,
    )
    # 1. Load data (multi-symbol via data_paths, or single path / directory)
    if config.data_paths:
        df = load_snapshots_from_paths(
            config.data_paths,
            time_min_ms=config.time_min_ms,
            time_max_ms=config.time_max_ms,
            symbol=config.symbol,
            add_symbol_from_path=True,
        )
    elif config.from_directory:
        df = load_snapshots_from_directory(
            config.data_path,
            time_min_ms=config.time_min_ms,
            time_max_ms=config.time_max_ms,
            symbol=config.symbol,
        )
    else:
        df = load_snapshots(
            config.data_path,
            time_min_ms=config.time_min_ms,
            time_max_ms=config.time_max_ms,
            symbol=config.symbol,
        )
    # Optional incremental/append: load additional Parquet and concatenate (walk-forward style).
    if config.append_paths:
        df_append = load_snapshots_from_paths(
            config.append_paths,
            time_min_ms=config.time_min_ms,
            time_max_ms=config.time_max_ms,
            symbol=config.symbol,
            add_symbol_from_path=True,
        )
        df = pd.concat([df, df_append], ignore_index=True)
    df = df.sort_values("timestamp").reset_index(drop=True)
    logger.info("data loaded rows=%d", len(df))
    data_symbols: Optional[list[str]] = None
    if "symbol" in df.columns:
        data_symbols = sorted(df["symbol"].unique().tolist())
        logger.info("symbols=%s", data_symbols)

    # When window_length > 1, compute features from full df then align df to same length (drop first w-1 rows).
    if config.window_length > 1:
        X = compute_features_batch(df, config.window_length)
        df = df.iloc[config.window_length - 1 :].reset_index(drop=True)
    else:
        X = None  # computed in step 3

    # Optional: write data manifest for reproducibility and parity
    if config.write_data_manifest:
        from mentat.pipeline.data_manifest import build_data_manifest, write_data_manifest as write_manifest_file
        out_dir = Path(config.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest = build_data_manifest(
            config.data_path,
            config.from_directory,
            df,
            data_paths=[str(p) for p in config.data_paths] if config.data_paths else None,
            append_paths=[str(p) for p in config.append_paths] if config.append_paths else None,
            include_checksums=config.include_data_checksums,
        )
        write_manifest_file(out_dir / f"{config.model_name}_data_manifest.json", manifest)

    # 2. Labels / target
    fwd = compute_forward_returns(df, n_steps=config.forward_n_steps)
    df = df.assign(forward_return=fwd)
    if config.model_type == "classifier":
        labels = label_direction(fwd, threshold=config.label_threshold)
        df = df.assign(label=labels)
        y_col = "label"
    else:
        # Regressor: use forward return as continuous target; no label column.
        df = df.assign(label=fwd)  # reuse "label" for pipeline uniformity
        y_col = "label"

    # 3. Features (batch) — X already set when window_length > 1
    all_names = feature_names(config.window_length)
    if config.feature_sets is not None:
        names = resolve_feature_names(config.feature_sets, config.window_length)
    else:
        names = config.feature_names_override if config.feature_names_override is not None else all_names
    allowed = set(all_names)
    for n in names:
        if n not in allowed:
            raise ValueError(f"Feature list contains unknown feature {n!r}; allowed: {all_names}")
    feature_indices = [all_names.index(n) for n in names] if names != all_names else None
    reg_estimator = "ridge" if config.estimator == "logistic" and config.model_type == "regressor" else config.estimator

    if X is None:
        X = compute_features_batch(df, config.window_length)
    if feature_indices is not None:
        X = X[:, feature_indices]
    y = df["label"].values.astype(np.float64)
    # Drop rows with no label for training
    valid = ~np.isnan(y)
    X_valid = np.nan_to_num(X[valid], nan=0.0)
    y_valid = y[valid]
    if len(y_valid) < config.min_train + config.min_val + config.min_test:
        raise ValueError(
            f"Not enough labeled rows: {len(y_valid)} (need at least "
            f"{config.min_train + config.min_val + config.min_test})"
        )
    if config.model_type == "classifier" and config.min_samples_per_class is not None and not minimum_samples_ok(
        df, "label", min_per_class=config.min_samples_per_class
    ):
        raise ValueError(
            f"Label distribution too imbalanced: need at least {config.min_samples_per_class} "
            "samples per class (1 and -1). Check data or lower min_samples_per_class."
        )

    # Optional: cross-validation (walk-forward) to report val metrics mean ± std
    cv_report: Optional[dict] = None
    if config.cv_folds is not None and config.cv_folds >= 2:
        n_folds = config.cv_folds
        if len(df) < config.min_train + n_folds * config.min_val:
            raise ValueError(
                f"Not enough rows for {n_folds} CV folds: need at least "
                f"{config.min_train + n_folds * config.min_val} (min_train={config.min_train}, min_val={config.min_val}); got {len(df)}"
            )
        val_metrics: list[float] = []
        for train_df, val_df, _tr, _vr in walk_forward_splits(
            df,
            n_folds=n_folds,
            min_train=config.min_train,
            min_val=config.min_val,
        ):
            train_end = len(train_df)
            val_end = train_end + len(val_df)
            train_mask = (np.arange(len(df)) < train_end) & valid
            val_mask = (np.arange(len(df)) >= train_end) & (np.arange(len(df)) < val_end) & valid
            X_cv_train = np.nan_to_num(X[train_mask], nan=0.0)
            y_cv_train = y[train_mask]
            X_cv_val = np.nan_to_num(X[val_mask], nan=0.0)
            y_cv_val = y[val_mask]
            if len(y_cv_train) < 2 or len(y_cv_val) < 1:
                continue
            if config.model_type == "regressor":
                tr = train_regressor(
                    X_cv_train, y_cv_train, X_cv_val, y_cv_val,
                    feature_names=names,
                    train_time_range=(0, 0), val_time_range=(0, 0),
                    scale=config.scale, alpha=config.alpha, random_state=config.random_state,
                    estimator=reg_estimator,
                    n_estimators=config.n_estimators,
                    max_depth=config.max_depth,
                    hidden_layer_sizes=config.hidden_layer_sizes,
                    mlp_max_iter=config.mlp_max_iter,
                )
                val_metrics.append(tr.val_r2 if tr.val_r2 is not None else 0.0)
            else:
                tr = train_classifier(
                    X_cv_train, y_cv_train, X_cv_val, y_cv_val,
                    feature_names=names,
                    train_time_range=(0, 0), val_time_range=(0, 0),
                    scale=config.scale, C=config.C, max_iter=config.max_iter, random_state=config.random_state,
                    estimator=config.estimator,
                    n_estimators=config.n_estimators,
                    max_depth=config.max_depth,
                    hidden_layer_sizes=config.hidden_layer_sizes,
                    mlp_max_iter=config.mlp_max_iter,
                )
                val_metrics.append(tr.val_accuracy)
        if val_metrics:
            mean_m = float(np.mean(val_metrics))
            std_m = float(np.std(val_metrics)) if len(val_metrics) > 1 else 0.0
            cv_report = {
                "n_folds": n_folds,
                "val_mean": mean_m,
                "val_std": std_m,
                "metric": "val_r2" if config.model_type == "regressor" else "val_accuracy",
            }

    # 4. Time split (contiguous by row order)
    splits = time_split(
        df,
        train_ratio=config.train_ratio,
        val_ratio=config.val_ratio,
        test_ratio=config.test_ratio,
        min_train=config.min_train,
        min_val=config.min_val,
        min_test=config.min_test,
    )
    n_train = len(splits.train)
    n_val = len(splits.val)
    train_slice = slice(0, n_train)
    val_slice = slice(n_train, n_train + n_val)

    # Training/val use only rows with valid labels
    train_mask = np.zeros(len(df), dtype=bool)
    train_mask[train_slice] = True
    train_mask &= valid
    val_mask = np.zeros(len(df), dtype=bool)
    val_mask[val_slice] = True
    val_mask &= valid
    X_train = np.nan_to_num(X[train_mask], nan=0.0)
    y_train = y[train_mask]
    X_val = np.nan_to_num(X[val_mask], nan=0.0)
    y_val = y[val_mask]
    if len(y_train) < 2 or len(y_val) < 1:
        raise ValueError("Train or validation set too small after filtering labeled rows.")

    # 5. Train (estimator: classifier uses logistic|random_forest|mlp; regressor uses ridge|random_forest|mlp)
    if config.model_type == "regressor":
        if reg_estimator not in ("ridge", "random_forest", "mlp"):
            raise ValueError(f"Regressor requires estimator ridge|random_forest|mlp; got {config.estimator!r}")
        train_result = train_regressor(
            X_train,
            y_train,
            X_val,
            y_val,
            feature_names=names,
            train_time_range=splits.train_time_range,
            val_time_range=splits.val_time_range,
            scale=config.scale,
            alpha=config.alpha,
            random_state=config.random_state,
            estimator=reg_estimator,
            n_estimators=config.n_estimators,
            max_depth=config.max_depth,
            hidden_layer_sizes=config.hidden_layer_sizes,
            mlp_max_iter=config.mlp_max_iter,
        )
    else:
        if config.estimator not in ("logistic", "random_forest", "mlp"):
            raise ValueError(f"Classifier requires estimator logistic|random_forest|mlp; got {config.estimator!r}")
        train_result = train_classifier(
            X_train,
            y_train,
            X_val,
            y_val,
            feature_names=names,
            train_time_range=splits.train_time_range,
            val_time_range=splits.val_time_range,
            scale=config.scale,
            C=config.C,
            max_iter=config.max_iter,
            random_state=config.random_state,
            estimator=config.estimator,
            n_estimators=config.n_estimators,
            max_depth=config.max_depth,
            hidden_layer_sizes=config.hidden_layer_sizes,
            mlp_max_iter=config.mlp_max_iter,
        )

    # Optional: Platt calibration (classifier only); fit on validation set, use calibrated score for backtest and doc.
    calibration_params: Optional[dict[str, float]] = None
    predict_fn_for_backtest = None
    if config.model_type == "classifier" and config.calibrate and hasattr(train_result.model, "decision_function"):
        raw_val = train_result.model.decision_function(X_val)
        A, B = fit_platt(raw_val, y_val)
        calibration_params = {"A": A, "B": B}

        def _calibrated_predict(X: np.ndarray) -> np.ndarray:
            raw = train_result.model.decision_function(X)
            return np.atleast_1d(apply_platt(raw, A, B))

        predict_fn_for_backtest = _calibrated_predict

    # 6. Backtest on test set
    test_df = splits.test
    backtest_cfg = BacktestConfig(
        size=config.backtest_size,
        position_size_mode=config.position_size_mode,
        position_fraction=config.position_fraction,
        taker_fee_rate=config.taker_fee_rate,
        slippage_ticks=config.slippage_ticks,
        starting_equity=config.starting_equity,
        latency_snapshots=config.latency_snapshots,
    )
    precomputed_test_X = X[n_train + n_val :] if config.window_length > 1 else None
    backtest_result = run_backtest(
        test_df,
        train_result.model,
        config=backtest_cfg,
        buy_threshold=config.buy_threshold,
        sell_threshold=config.sell_threshold,
        scaler=train_result.scaler,
        feature_indices=feature_indices,
        predict_fn=predict_fn_for_backtest,
        precomputed_X=precomputed_test_X,
    )

    logger.info(
        "backtest complete sharpe=%.4f net_pnl=%.2f trades=%d",
        backtest_result.sharpe_ratio, backtest_result.net_pnl, backtest_result.num_trades,
    )
    # 6b. Backtest validation gate (optional): require min Sharpe and/or max drawdown before export.
    if config.min_sharpe_for_export is not None and backtest_result.sharpe_ratio < config.min_sharpe_for_export:
        raise ValueError(
            f"Backtest validation failed: Sharpe {backtest_result.sharpe_ratio:.4f} "
            f"below minimum {config.min_sharpe_for_export}. Refusing to export."
        )
    if config.max_drawdown_pct_for_export is not None:
        dd_pct = (backtest_result.max_drawdown / backtest_cfg.starting_equity) * 100.0
        if dd_pct > config.max_drawdown_pct_for_export:
            raise ValueError(
                f"Backtest validation failed: max drawdown {dd_pct:.2f}% "
                f"exceeds allowed {config.max_drawdown_pct_for_export}%. Refusing to export."
            )

    # Optional stress-test scenarios: run backtest with preset params and collect for short doc.
    scenario_results: list[tuple[str, BacktestResult]] = []
    if config.backtest_scenarios:
        from mentat.backtest.scenarios import apply_scenario
        for name in config.backtest_scenarios:
            scenario_cfg = apply_scenario(backtest_cfg, name)
            scenario_result = run_backtest(
                test_df,
                train_result.model,
                config=scenario_cfg,
                buy_threshold=config.buy_threshold,
                sell_threshold=config.sell_threshold,
                scaler=train_result.scaler,
                feature_indices=feature_indices,
                predict_fn=predict_fn_for_backtest,
                precomputed_X=precomputed_test_X,
            )
            scenario_results.append((name, scenario_result))

    # Optional per-symbol backtest: run backtest on each symbol's test slice and collect for short doc.
    per_symbol_results: list[tuple[str, BacktestResult]] = []
    if config.per_symbol_backtest and "symbol" in test_df.columns:
        for sym in sorted(test_df["symbol"].unique().tolist()):
            sub = test_df[test_df["symbol"] == sym]
            if len(sub) < 2:
                continue
            sub_X = X[sub.index] if config.window_length > 1 else None
            res = run_backtest(
                sub,
                train_result.model,
                config=backtest_cfg,
                buy_threshold=config.buy_threshold,
                sell_threshold=config.sell_threshold,
                scaler=train_result.scaler,
                feature_indices=feature_indices,
                predict_fn=predict_fn_for_backtest,
                precomputed_X=sub_X,
            )
            per_symbol_results.append((str(sym), res))

    # 7. Export
    out_dir = Path(config.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / f"{config.model_name}.onnx"
    model_doc = export_sklearn_to_onnx(
        train_result.model,
        num_features=len(names),
        path=onnx_path,
    )
    if train_result.model_type == "regressor":
        model_doc = ModelDoc(
            input_name=model_doc.input_name,
            input_shape=model_doc.input_shape,
            output_name=model_doc.output_name,
            output_shape=model_doc.output_shape,
            signal_mapping="Output: continuous score (e.g. predicted forward return). score > buy_threshold -> buy, score < sell_threshold -> sell.",
            preprocessing=model_doc.preprocessing,
        )
    feature_config_path = out_dir / f"{config.model_name}_feature_config.json"
    normalization: dict[str, dict[str, float]] | None = None
    if train_result.scaler is not None:
        # Export mean/std so Crank can apply same StandardScaler-style normalization.
        normalization = {
            names[i]: {
                "mean": float(train_result.scaler.mean_[i]),
                "std": float(train_result.scaler.scale_[i]),
            }
            for i in range(len(names))
        }
    research_fnames: list[str] | None = None
    if config.research_features_entity_id:
        from mentat.features.config import get_research_feature_names
        research_fnames = get_research_feature_names(config.research_features_entity_id)
    export_feature_config(
        feature_config_path,
        feature_names_list=names,
        normalization=normalization,
        window_length=config.window_length,
        research_entity_id=config.research_features_entity_id,
        research_feature_names=research_fnames or None,
    )
    # Train-set feature stats for drift monitoring (mean, std, quantiles per feature).
    from mentat.export.feature_stats import export_feature_stats as write_feature_stats
    write_feature_stats(out_dir / f"{config.model_name}_feature_stats.json", X_train, names)
    # Optional: feature importance from linear model coefficients.
    importance = compute_feature_importance(train_result.model, names)
    if importance:
        import json
        with open(out_dir / f"{config.model_name}_feature_importance.json", "w") as f:
            json.dump(importance, f, indent=2)
    if cv_report is not None:
        import json as _json
        with open(out_dir / f"{config.model_name}_cv_report.json", "w") as f:
            _json.dump(cv_report, f, indent=2)
    if train_result.model_type == "classifier" and train_result.val_roc_auc is not None:
        import json as _json
        with open(out_dir / f"{config.model_name}_roc_report.json", "w") as f:
            _json.dump(
                {
                    "roc_auc": float(train_result.val_roc_auc),
                    "roc_curve": train_result.val_roc_curve,
                    "n_val": int(train_result.n_val),
                },
                f,
                indent=2,
            )
    if calibration_params is not None:
        import json as _json
        with open(out_dir / f"{config.model_name}_calibration_params.json", "w") as f:
            _json.dump(calibration_params, f, indent=2)
    short_doc_path = out_dir / f"{config.model_name}_short_doc.md"
    extra: dict = {
        "forward_n_steps": config.forward_n_steps,
        "backtest_sharpe": backtest_result.sharpe_ratio,
        "backtest_net_pnl": backtest_result.net_pnl,
    }
    if train_result.model_type == "classifier":
        extra["label_threshold"] = config.label_threshold
        extra["val_accuracy"] = train_result.val_accuracy
        extra["val_roc_auc"] = train_result.val_roc_auc
    else:
        extra["val_r2"] = train_result.val_r2
        extra["val_mae"] = train_result.val_mae
    position_sizing_desc: Optional[str] = None
    if config.position_size_mode != "fixed":
        position_sizing_desc = f"{config.position_size_mode}: {config.position_fraction * 100:.1f}% of equity per trade"
    write_short_doc(
        short_doc_path,
        labeling_rule=config.labeling_rule_doc,
        train_time_range=splits.train_time_range,
        val_time_range=splits.val_time_range,
        test_time_range=splits.test_time_range,
        buy_threshold=config.buy_threshold,
        sell_threshold=config.sell_threshold,
        model_doc=model_doc,
        extra=extra,
        feature_importance=importance,
        model_version=config.model_version,
        position_sizing=position_sizing_desc,
        backtest_scenarios=scenario_results if scenario_results else None,
        data_symbols=data_symbols,
        cross_validation=cv_report,
        calibration=calibration_params,
        per_symbol_backtest=per_symbol_results if per_symbol_results else None,
    )
    # Optional manifest for Crank Control ML panel (version, created_at).
    if config.model_version:
        import json
        from datetime import datetime, timezone
        manifest_path = out_dir / f"{config.model_name}_manifest.json"
        with open(manifest_path, "w") as f:
            json.dump({
                "version": config.model_version,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }, f, indent=2)

    # ── Governance: record lineage and model card (best-effort) ──
    try:
        from mentat.governance.service import get_governance_service
        gov = get_governance_service()
        if gov is not None:
            import hashlib
            cfg_hash = hashlib.sha256(str(sorted(vars(config).items())).encode()).hexdigest()[:16]
            feat_hash = hashlib.sha256(",".join(feature_config.get("feature_names", [])).encode()).hexdigest()[:16]
            lineage_id = gov.record_lineage(
                model_id=config.model_name,
                dataset_hash=cfg_hash,
                feature_hash=feat_hash,
                config_hash=cfg_hash,
                metadata={
                    "estimator": config.estimator,
                    "model_type": config.model_type,
                    "onnx_path": str(onnx_path),
                },
            )
            gov.upsert_model_card(
                model_id=config.model_name,
                model_name=config.model_name,
                model_type=config.model_type,
                performance_metrics={
                    "sharpe_ratio": backtest_result.sharpe_ratio,
                    "net_pnl": backtest_result.net_pnl,
                    "max_drawdown": backtest_result.max_drawdown,
                    "num_trades": backtest_result.num_trades,
                    "win_rate": backtest_result.win_rate,
                },
                feature_names=feature_config.get("feature_names", []),
                hyperparameters={
                    "estimator": config.estimator,
                    "C": config.C,
                    "random_state": config.random_state,
                },
                lineage_id=lineage_id,
            )
            logger.info("governance: lineage + model card recorded for %s", config.model_name)
    except Exception as e:
        logger.debug("governance integration skipped: %s", e)

    logger.info(
        "pipeline done onnx=%s feature_config=%s short_doc=%s",
        onnx_path, feature_config_path, short_doc_path,
    )
    return PipelineResult(
        train_result=train_result,
        backtest_result=backtest_result,
        test_time_range=splits.test_time_range,
        onnx_path=onnx_path,
        feature_config_path=feature_config_path,
        short_doc_path=short_doc_path,
        model_doc=model_doc,
    )
