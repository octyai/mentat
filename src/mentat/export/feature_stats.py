# Export train-set feature statistics for drift monitoring.

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def compute_feature_stats(
    X: np.ndarray,
    feature_names: list[str],
    *,
    quantiles: tuple[float, ...] = (0.25, 0.5, 0.75),
) -> dict[str, dict[str, float]]:
    """Compute per-feature mean, std, and quantiles from a 2D feature matrix (e.g. training set).

    Used for drift monitoring: compare live feature distributions to these train-set stats.

    Args:
        X: Shape (n_samples, n_features); typically training features before or after scaling.
        feature_names: Ordered list of feature names; length must match X.shape[1].
        quantiles: Quantiles to compute (default 0.25, 0.5, 0.75).

    Returns:
        Dict mapping feature_name -> {"mean", "std", "q25", "q50", "q75", ...} (quantile keys from quantiles).
    """
    if X.shape[1] != len(feature_names):
        raise ValueError(f"X.shape[1] ({X.shape[1]}) != len(feature_names) ({len(feature_names)})")
    result: dict[str, dict[str, float]] = {}
    for j, name in enumerate(feature_names):
        col = X[:, j].astype(np.float64)
        mean = float(np.mean(col))
        std = float(np.std(col))
        if np.isnan(std) or std <= 0:
            std = 0.0
        stats: dict[str, float] = {"mean": mean, "std": std}
        for q in quantiles:
            key = f"q{int(q * 100)}"
            stats[key] = float(np.quantile(col, q))
        result[name] = stats
    return result


def export_feature_stats(
    path: str | Path,
    X: np.ndarray,
    feature_names: list[str],
    *,
    quantiles: tuple[float, ...] = (0.25, 0.5, 0.75),
) -> None:
    """Write feature_stats.json with per-feature mean, std, and quantiles from the training set.

    For drift monitoring: Crank Control or a drift service can compare live feature
    distributions to these train-set stats.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stats = compute_feature_stats(X, feature_names, quantiles=quantiles)
    with open(path, "w") as f:
        json.dump(stats, f, indent=2)


def compare_feature_stats(
    baseline: dict[str, dict[str, float]],
    current: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Compare current feature stats to baseline (train-set); for drift monitoring.

    Args:
        baseline: Per-feature dict with at least "mean" and "std" (e.g. from feature_stats.json).
        current: Same structure from live or recent data.

    Returns:
        Dict with "per_feature": {name: {"mean_diff", "std_ratio", "drift_score"}},
        "overall_drift_score": float (mean of per-feature drift scores),
        "features": list of feature names compared.
    """
    per_feature: dict[str, dict[str, float]] = {}
    names = [n for n in baseline if n in current and "mean" in baseline[n] and "mean" in current[n]]
    for name in names:
        b, c = baseline[name], current[name]
        mean_b, std_b = b.get("mean", 0.0), b.get("std") or 0.0
        mean_c, std_c = c.get("mean", 0.0), c.get("std") or 0.0
        mean_diff = float(mean_c - mean_b)
        # Avoid div by zero; std_ratio = current/baseline
        std_ratio = float(std_c / std_b) if std_b > 0 else (1.0 if std_c == 0 else float("inf"))
        # Simple drift score: normalized mean shift + std change (0 = no drift, higher = more drift)
        drift_score = abs(mean_diff) / (std_b + 1e-9) + abs(std_ratio - 1.0)
        per_feature[name] = {"mean_diff": mean_diff, "std_ratio": std_ratio, "drift_score": float(drift_score)}
    overall = float(np.mean([per_feature[n]["drift_score"] for n in names])) if names else 0.0
    logger.info("drift comparison features=%d overall_drift_score=%.4f", len(names), overall)
    if overall > 1.0:
        logger.warning("high drift detected overall_drift_score=%.4f", overall)
    return {
        "per_feature": per_feature,
        "overall_drift_score": overall,
        "features": names,
    }
