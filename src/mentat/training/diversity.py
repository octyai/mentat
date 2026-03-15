"""Ensemble diversity metrics: Q-statistic, correlation, disagreement, Kohavi-Wolpert variance."""

from __future__ import annotations

import numpy as np
from typing import Any


def q_statistic(preds_a: np.ndarray, preds_b: np.ndarray, y_true: np.ndarray) -> float:
    """Yule's Q-statistic: measures pairwise classifier agreement.

    Q = 1 means perfect agreement, Q = -1 means perfect disagreement.
    """
    correct_a = (preds_a == y_true).astype(int)
    correct_b = (preds_b == y_true).astype(int)
    n11 = np.sum(correct_a & correct_b)
    n00 = np.sum((1 - correct_a) & (1 - correct_b))
    n10 = np.sum(correct_a & (1 - correct_b))
    n01 = np.sum((1 - correct_a) & correct_b)
    denom = n11 * n00 + n10 * n01
    if denom == 0:
        return 0.0
    return float((n11 * n00 - n10 * n01) / denom)


def correlation_diversity(preds_a: np.ndarray, preds_b: np.ndarray) -> float:
    """Pearson correlation between two sets of predictions."""
    if len(preds_a) < 2:
        return 0.0
    corr = np.corrcoef(preds_a.astype(float), preds_b.astype(float))
    return float(corr[0, 1]) if not np.isnan(corr[0, 1]) else 0.0


def disagreement_measure(preds_a: np.ndarray, preds_b: np.ndarray) -> float:
    """Fraction of samples where two classifiers disagree."""
    if len(preds_a) == 0:
        return 0.0
    return float(np.mean(preds_a != preds_b))


def kohavi_wolpert_variance(predictions_matrix: np.ndarray, y_true: np.ndarray) -> float:
    """Kohavi-Wolpert variance: measures diversity across an ensemble.

    predictions_matrix: (n_samples, n_models) array of predictions.
    """
    n_samples, n_models = predictions_matrix.shape
    if n_models < 2 or n_samples == 0:
        return 0.0

    variance = 0.0
    for i in range(n_samples):
        correct = np.sum(predictions_matrix[i] == y_true[i])
        incorrect = n_models - correct
        variance += correct * incorrect

    return float(variance / (n_samples * n_models * n_models))


def ensemble_diversity_report(
    predictions: list[np.ndarray],
    y_true: np.ndarray,
    model_names: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a diversity report for an ensemble of classifiers."""
    n_models = len(predictions)
    if model_names is None:
        model_names = [f"model_{i}" for i in range(n_models)]

    # Pairwise Q-statistics
    q_stats = {}
    disagreements = {}
    correlations = {}
    for i in range(n_models):
        for j in range(i + 1, n_models):
            key = f"{model_names[i]}_vs_{model_names[j]}"
            q_stats[key] = q_statistic(predictions[i], predictions[j], y_true)
            disagreements[key] = disagreement_measure(predictions[i], predictions[j])
            correlations[key] = correlation_diversity(predictions[i], predictions[j])

    # Kohavi-Wolpert
    pred_matrix = np.column_stack(predictions)
    kw_var = kohavi_wolpert_variance(pred_matrix, y_true)

    return {
        "n_models": n_models,
        "model_names": model_names,
        "q_statistics": q_stats,
        "disagreements": disagreements,
        "correlations": correlations,
        "kohavi_wolpert_variance": kw_var,
        "mean_q_statistic": float(np.mean(list(q_stats.values()))) if q_stats else 0.0,
        "mean_disagreement": float(np.mean(list(disagreements.values()))) if disagreements else 0.0,
    }
