"""Walk-forward optimization with per-window training and out-of-sample aggregation."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class WalkForwardConfig:
    """Configuration for walk-forward optimization."""

    n_windows: int = 5
    window_mode: str = "anchored"  # "anchored" or "sliding"
    train_ratio: float = 0.7
    # Grid search params (param_name -> values)
    param_grid: dict[str, list[Any]] = field(default_factory=dict)
    # Scoring
    scoring_metric: str = "sharpe_ratio"  # metric to optimize
    # Estimator
    estimator: str = "logistic"
    random_state: int = 42


@dataclass
class WindowResult:
    """Result from a single walk-forward window."""

    window_index: int
    train_size: int
    test_size: int
    best_params: dict[str, Any]
    in_sample_metrics: dict[str, float]
    out_of_sample_metrics: dict[str, float]


def run_walk_forward(
    df: pd.DataFrame,
    feature_names: list[str],
    config: WalkForwardConfig,
    label_col: str = "label",
) -> dict[str, Any]:
    """Run walk-forward optimization.

    For each window:
    1. Split into train/test
    2. Grid search over param_grid (if any)
    3. Train best model
    4. Evaluate on OOS portion

    Returns aggregated OOS metrics and per-window results.
    """
    from mentat.labeling.splits import walk_forward_splits, sliding_window_splits
    from mentat.training.trainer import train_classifier

    n = len(df)

    # Generate splits; normalise each into (train_df, val_df, train_time_range, val_time_range).
    # walk_forward_splits yields 4-tuples; sliding_window_splits returns TrainValTestSplits objects.
    if config.window_mode == "sliding":
        window_size = n // config.n_windows
        step_size = max(1, window_size // 2)
        raw_splits = sliding_window_splits(
            df,
            window_size=window_size,
            step_size=step_size,
            train_ratio=config.train_ratio,
        )
        # Limit to requested windows
        raw_splits = raw_splits[: config.n_windows]
        # Normalise to 4-tuples
        splits: list[tuple[pd.DataFrame, pd.DataFrame, tuple[int, int], tuple[int, int]]] = [
            (s.train, s.val, s.train_time_range, s.val_time_range)
            for s in raw_splits
        ]
    else:
        # Anchored: walk_forward_splits is a generator of 4-tuples
        splits = list(walk_forward_splits(df, n_folds=config.n_windows))

    if not splits:
        raise ValueError("No windows generated")

    window_results: list[dict[str, Any]] = []
    oos_metrics_list: list[dict[str, float]] = []
    best_params_per_window: list[dict[str, Any]] = []

    for i, (train_df, test_df, train_time_range, val_time_range) in enumerate(splits):
        if label_col not in train_df.columns or label_col not in test_df.columns:
            logger.warning("window %d: missing label column", i)
            continue

        # Extract features and labels
        X_train = train_df[feature_names].values.astype(np.float64)
        y_train = train_df[label_col].values.astype(np.float64)
        X_test = test_df[feature_names].values.astype(np.float64)
        y_test = test_df[label_col].values.astype(np.float64)

        # Remove NaN rows by label
        mask_tr = ~np.isnan(y_train)
        mask_te = ~np.isnan(y_test)
        X_train, y_train = X_train[mask_tr], y_train[mask_tr]
        X_test, y_test = X_test[mask_te], y_test[mask_te]

        if len(X_train) < 20 or len(X_test) < 5:
            logger.warning(
                "window %d: insufficient samples (train=%d, test=%d)",
                i,
                len(X_train),
                len(X_test),
            )
            continue

        # Simple grid search (if param_grid provided)
        best_params: dict[str, Any] = {}
        if config.param_grid:
            best_score = -float("inf")
            param_combos = _param_combinations(config.param_grid)
            for params in param_combos:
                try:
                    train_kwargs = {
                        k: v
                        for k, v in params.items()
                        if k in ("C", "max_iter", "n_estimators", "max_depth")
                    }
                    result = train_classifier(
                        X_train,
                        y_train,
                        X_test,
                        y_test,
                        feature_names=feature_names,
                        train_time_range=train_time_range,
                        val_time_range=val_time_range,
                        estimator=config.estimator,
                        random_state=config.random_state,
                        **train_kwargs,
                    )
                    score = result.val_f1
                    if score > best_score:
                        best_score = score
                        best_params = dict(params)
                except Exception as exc:
                    logger.debug("grid search failed for %s: %s", params, exc)

        # Train with best params
        try:
            train_kwargs = {
                k: v
                for k, v in best_params.items()
                if k in ("C", "max_iter", "n_estimators", "max_depth")
            }
            train_result = train_classifier(
                X_train,
                y_train,
                X_test,
                y_test,
                feature_names=feature_names,
                train_time_range=train_time_range,
                val_time_range=val_time_range,
                estimator=config.estimator,
                random_state=config.random_state,
                **train_kwargs,
            )

            # OOS metrics — use already-scaled X_test from train_result where possible.
            from sklearn.metrics import accuracy_score, f1_score

            if train_result.scaler is not None:
                X_test_scaled = train_result.scaler.transform(
                    np.nan_to_num(X_test, nan=0.0)
                )
            else:
                X_test_scaled = np.nan_to_num(X_test, nan=0.0)

            oos_preds = train_result.model.predict(X_test_scaled)
            oos_acc = accuracy_score(y_test, oos_preds)
            oos_f1 = f1_score(y_test, oos_preds, average="weighted", zero_division=0)

            oos_metrics: dict[str, float] = {
                "accuracy": float(oos_acc),
                "f1": float(oos_f1),
                "n_test": float(len(X_test)),
            }
            oos_metrics_list.append(oos_metrics)

            window_results.append(
                {
                    "window": i,
                    "train_size": len(X_train),
                    "test_size": len(X_test),
                    "best_params": best_params,
                    "in_sample": {
                        "accuracy": float(train_result.val_accuracy),
                        "f1": float(train_result.val_f1),
                    },
                    "out_of_sample": oos_metrics,
                }
            )
            best_params_per_window.append(best_params)

        except Exception as exc:
            logger.warning("window %d training failed: %s", i, exc)

    if not oos_metrics_list:
        return {"error": "No windows produced results", "n_windows": len(splits)}

    # Aggregate OOS metrics
    agg: dict[str, Any] = {}
    for key in oos_metrics_list[0]:
        if key == "n_test":
            continue
        values = [m[key] for m in oos_metrics_list]
        agg[key] = {
            "mean": float(np.mean(values)),
            "std": float(np.std(values)),
            "min": float(np.min(values)),
            "max": float(np.max(values)),
        }

    # Consistency ratio: fraction of windows where OOS f1 > 0.5
    metric_key = "f1"
    consistency = sum(
        1 for m in oos_metrics_list if m.get(metric_key, 0) > 0.5
    ) / len(oos_metrics_list)

    # Parameter stability
    param_stability = _compute_param_stability(best_params_per_window)

    return {
        "n_windows": len(window_results),
        "window_results": window_results,
        "aggregate_oos": agg,
        "consistency_ratio": float(consistency),
        "param_stability": param_stability,
        "config": {
            "n_windows": config.n_windows,
            "window_mode": config.window_mode,
            "estimator": config.estimator,
        },
    }


def _param_combinations(param_grid: dict[str, list[Any]]) -> list[dict[str, Any]]:
    """Generate all combinations from param grid."""
    if not param_grid:
        return [{}]
    combos: list[dict[str, Any]] = [{}]
    for key, vals in param_grid.items():
        new_combos: list[dict[str, Any]] = []
        for combo in combos:
            for v in vals:
                new_combo = dict(combo)
                new_combo[key] = v
                new_combos.append(new_combo)
        combos = new_combos
    return combos


def _compute_param_stability(params_list: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute parameter stability across windows."""
    if not params_list:
        return {}
    all_keys: set[str] = set()
    for p in params_list:
        all_keys.update(p.keys())

    stability: dict[str, Any] = {}
    for key in all_keys:
        values = [p.get(key) for p in params_list if key in p]
        if not values:
            continue
        if all(isinstance(v, (int, float)) for v in values):
            arr = np.array(values, dtype=float)
            mean = float(np.mean(arr))
            cv = float(np.std(arr) / mean) if abs(mean) > 1e-10 else 0.0
            drift = "stable" if cv < 0.2 else "moderate" if cv < 0.5 else "unstable"
            stability[key] = {
                "mean": mean,
                "std": float(np.std(arr)),
                "cv": cv,
                "values": [float(v) for v in values],
                "drift": drift,
            }
        else:
            counts = Counter(str(v) for v in values)
            stability[key] = {
                "values": [str(v) for v in values],
                "mode": counts.most_common(1)[0][0],
                "unique_count": len(counts),
            }
    return stability
