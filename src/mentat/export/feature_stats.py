# Export train-set feature statistics for drift monitoring.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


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
