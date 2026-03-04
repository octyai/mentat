# Walk-forward validation, placebo tests, and latency sensitivity for strategy candidates.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def walk_forward_validate(
    df: pd.DataFrame,
    feature_names: list[str],
    *,
    target: str = "outcome",
    n_folds: int = 5,
    min_train: int = 30,
    max_depth: int = 4,
    min_samples_leaf: int = 10,
    random_state: int = 42,
) -> dict[str, Any]:
    """Expanding-window walk-forward validation of rule-based strategy.

    Trains on expanding window, tests on next fold. Reports OOS metrics.

    Args:
        df: Enriched trade DataFrame with feature columns and target.
        feature_names: Feature columns to use.
        target: "outcome" (win/loss) or "side" (buy/sell).
        n_folds: Number of walk-forward folds.
        min_train: Minimum training samples before first test.
        max_depth: Tree max depth.
        min_samples_leaf: Min samples per leaf.
        random_state: Random seed.

    Returns:
        Dict with per-fold metrics and aggregated OOS performance.
    """
    from sklearn.tree import DecisionTreeClassifier

    available = [f for f in feature_names if f in df.columns]
    if len(available) < 2:
        return {"error": "Too few features", "folds": []}

    X = df[available].values.astype(np.float64)
    X = np.nan_to_num(X, nan=0.0)

    if target == "outcome":
        if "outcome" in df.columns:
            y = (df["outcome"] == "win").astype(int).values
        elif "realized_pnl" in df.columns:
            y = (df["realized_pnl"] > 0).astype(int).values
        else:
            return {"error": "No target column", "folds": []}
    else:
        y = (df["side"] == "buy").astype(int).values

    n = len(y)
    if n < min_train + n_folds:
        return {"error": f"Too few samples ({n})", "folds": []}

    fold_size = max(1, (n - min_train) // n_folds)
    folds: list[dict[str, Any]] = []
    all_preds: list[int] = []
    all_true: list[int] = []
    all_pnls: list[float] = []

    pnl_col = df["realized_pnl"].values if "realized_pnl" in df.columns else np.zeros(n)

    for fold_idx in range(n_folds):
        train_end = min_train + fold_idx * fold_size
        test_start = train_end
        test_end = min(test_start + fold_size, n)

        if train_end >= n or test_start >= test_end:
            break

        X_train, y_train = X[:train_end], y[:train_end]
        X_test, y_test = X[test_start:test_end], y[test_start:test_end]

        tree = DecisionTreeClassifier(
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            random_state=random_state,
        )
        tree.fit(X_train, y_train)

        preds = tree.predict(X_test)
        accuracy = float(np.mean(preds == y_test))

        # Simulated PnL: if we follow the model's prediction
        # When model says "win", we take the trade → get realized_pnl
        # When model says "loss", we skip → get 0
        fold_pnls = pnl_col[test_start:test_end].copy()
        # Zero out PnL where model says skip (prediction = 0 = loss)
        fold_pnls_filtered = np.where(preds == 1, fold_pnls, 0.0)
        total_pnl = float(fold_pnls_filtered.sum())

        all_preds.extend(preds.tolist())
        all_true.extend(y_test.tolist())
        all_pnls.extend(fold_pnls_filtered.tolist())

        folds.append({
            "fold": fold_idx,
            "train_size": train_end,
            "test_size": test_end - test_start,
            "accuracy": round(accuracy, 4),
            "total_pnl": round(total_pnl, 4),
            "n_trades_taken": int(preds.sum()),
        })

    if not folds:
        return {"error": "No folds completed", "folds": []}

    # Aggregate OOS metrics
    all_preds_arr = np.array(all_preds)
    all_true_arr = np.array(all_true)
    all_pnls_arr = np.array(all_pnls)

    oos_accuracy = float(np.mean(all_preds_arr == all_true_arr))
    oos_total_pnl = float(all_pnls_arr.sum())
    oos_mean_pnl = float(all_pnls_arr[all_pnls_arr != 0].mean()) if (all_pnls_arr != 0).any() else 0.0

    # Sharpe approximation (from per-trade PnL)
    nonzero_pnls = all_pnls_arr[all_pnls_arr != 0]
    if len(nonzero_pnls) > 1 and nonzero_pnls.std() > 0:
        sharpe = float(nonzero_pnls.mean() / nonzero_pnls.std() * np.sqrt(252))
    else:
        sharpe = 0.0

    # Max drawdown from cumulative PnL
    cum_pnl = np.cumsum(all_pnls_arr)
    running_max = np.maximum.accumulate(cum_pnl)
    drawdowns = running_max - cum_pnl
    max_drawdown = float(drawdowns.max()) if len(drawdowns) > 0 else 0.0

    return {
        "n_folds": len(folds),
        "oos_accuracy": round(oos_accuracy, 4),
        "oos_total_pnl": round(oos_total_pnl, 4),
        "oos_mean_pnl": round(oos_mean_pnl, 6),
        "oos_sharpe": round(sharpe, 4),
        "oos_max_drawdown": round(max_drawdown, 4),
        "oos_n_trades_taken": int(all_preds_arr.sum()),
        "folds": folds,
    }


def placebo_test(
    df: pd.DataFrame,
    feature_names: list[str],
    *,
    target: str = "outcome",
    n_shuffles: int = 100,
    max_depth: int = 4,
    min_samples_leaf: int = 10,
    random_state: int = 42,
) -> dict[str, Any]:
    """Run placebo tests by shuffling targets and measuring baseline accuracy.

    Establishes null distribution of accuracy under random labels.
    The real model should significantly exceed the placebo distribution.

    Returns:
        Dict with placebo_mean, placebo_std, placebo_p95, real_accuracy, p_value_empirical.
    """
    from sklearn.tree import DecisionTreeClassifier

    available = [f for f in feature_names if f in df.columns]
    if len(available) < 2:
        return {"error": "Too few features"}

    X = df[available].values.astype(np.float64)
    X = np.nan_to_num(X, nan=0.0)

    if target == "outcome":
        if "outcome" in df.columns:
            y = (df["outcome"] == "win").astype(int).values
        elif "realized_pnl" in df.columns:
            y = (df["realized_pnl"] > 0).astype(int).values
        else:
            return {"error": "No target column"}
    else:
        y = (df["side"] == "buy").astype(int).values

    n = len(y)
    if n < 20:
        return {"error": f"Too few samples ({n})"}

    # Real accuracy (train on first 70%, test on last 30%)
    split = int(n * 0.7)
    tree = DecisionTreeClassifier(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=random_state,
    )
    tree.fit(X[:split], y[:split])
    real_accuracy = float(tree.score(X[split:], y[split:]))

    # Placebo shuffles
    rng = np.random.RandomState(random_state)
    placebo_accuracies: list[float] = []
    for _ in range(n_shuffles):
        y_shuffled = rng.permutation(y)
        tree_p = DecisionTreeClassifier(
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            random_state=random_state,
        )
        tree_p.fit(X[:split], y_shuffled[:split])
        acc = float(tree_p.score(X[split:], y_shuffled[split:]))
        placebo_accuracies.append(acc)

    placebo_arr = np.array(placebo_accuracies)
    placebo_mean = float(placebo_arr.mean())
    placebo_std = float(placebo_arr.std())
    placebo_p95 = float(np.percentile(placebo_arr, 95))

    # Empirical p-value: fraction of placebos >= real accuracy
    p_value = float(np.mean(placebo_arr >= real_accuracy))

    return {
        "real_accuracy": round(real_accuracy, 4),
        "placebo_mean": round(placebo_mean, 4),
        "placebo_std": round(placebo_std, 4),
        "placebo_p95": round(placebo_p95, 4),
        "p_value_empirical": round(p_value, 4),
        "n_shuffles": n_shuffles,
        "significant": p_value < 0.05,
    }


def latency_sensitivity(
    df: pd.DataFrame,
    feature_names: list[str],
    *,
    target: str = "outcome",
    max_delay_steps: int = 10,
    max_depth: int = 4,
    min_samples_leaf: int = 10,
    random_state: int = 42,
) -> dict[str, Any]:
    """Measure how strategy performance degrades with signal delay.

    Simulates delayed predictions by shifting the predicted actions forward,
    while keeping the actual PnL outcomes aligned.

    Returns:
        Dict with delay curve: list of {delay, accuracy, pnl, pnl_pct_of_baseline}.
    """
    from sklearn.tree import DecisionTreeClassifier

    available = [f for f in feature_names if f in df.columns]
    if len(available) < 2:
        return {"error": "Too few features", "curve": []}

    X = df[available].values.astype(np.float64)
    X = np.nan_to_num(X, nan=0.0)

    if target == "outcome":
        if "realized_pnl" in df.columns:
            y = (df["realized_pnl"] > 0).astype(int).values
        elif "outcome" in df.columns:
            y = (df["outcome"] == "win").astype(int).values
        else:
            return {"error": "No target column", "curve": []}
    else:
        y = (df["side"] == "buy").astype(int).values

    pnl_col = df["realized_pnl"].values if "realized_pnl" in df.columns else np.zeros(len(y))

    n = len(y)
    split = int(n * 0.7)
    if split < 20 or n - split < 10:
        return {"error": "Too few samples", "curve": []}

    # Train once on first 70%
    tree = DecisionTreeClassifier(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=random_state,
    )
    tree.fit(X[:split], y[:split])

    test_X = X[split:]
    test_y = y[split:]
    test_pnl = pnl_col[split:]
    n_test = len(test_y)

    curve: list[dict[str, Any]] = []
    baseline_pnl: float | None = None

    for delay in range(max_delay_steps + 1):
        preds = tree.predict(test_X)

        if delay > 0:
            # Shift predictions forward (delay) — predictions are stale
            preds = np.roll(preds, delay)
            preds[:delay] = 0  # No action during warmup

        # Accuracy on valid portion
        valid_start = delay
        if valid_start >= n_test:
            break

        acc = float(np.mean(preds[valid_start:] == test_y[valid_start:]))

        # PnL: take trades where model says "win"
        filtered_pnl = np.where(preds == 1, test_pnl, 0.0)
        total_pnl = float(filtered_pnl[valid_start:].sum())

        if delay == 0:
            baseline_pnl = total_pnl

        pnl_pct = (total_pnl / baseline_pnl * 100) if baseline_pnl and baseline_pnl != 0 else 0.0

        curve.append({
            "delay_steps": delay,
            "accuracy": round(acc, 4),
            "total_pnl": round(total_pnl, 4),
            "pnl_pct_of_baseline": round(pnl_pct, 2),
        })

    # Classify latency sensitivity
    if len(curve) >= 3 and baseline_pnl and baseline_pnl != 0:
        pnl_at_2 = curve[min(2, len(curve) - 1)]["total_pnl"]
        decay = 1.0 - (pnl_at_2 / baseline_pnl) if baseline_pnl != 0 else 0.0
        if decay > 0.5:
            sensitivity = "high (likely latency-dependent)"
        elif decay > 0.2:
            sensitivity = "moderate"
        else:
            sensitivity = "low (robust to delay)"
    else:
        sensitivity = "unknown"
        decay = 0.0

    return {
        "curve": curve,
        "sensitivity": sensitivity,
        "decay_at_2_steps": round(decay, 4) if isinstance(decay, float) else 0.0,
        "baseline_pnl": round(baseline_pnl, 4) if baseline_pnl is not None else 0.0,
    }
