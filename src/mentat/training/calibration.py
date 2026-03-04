# Optional probability calibration (Platt scaling) for classifiers.
# Fit on validation set; document A, B in short doc so Crank can apply: calibrated_score = sigmoid(A*raw + B).

from __future__ import annotations

import logging
from typing import Optional

import numpy as np
from sklearn.linear_model import LogisticRegression

logger = logging.getLogger(__name__)


def fit_platt(
    raw_scores: np.ndarray,
    y: np.ndarray,
    *,
    random_state: Optional[int] = 42,
) -> tuple[float, float]:
    """Fit Platt scaling (sigmoid) on raw classifier scores.

    calibrated_score = 1 / (1 + exp(-(A * raw + B))) = P(y=1).

    Args:
        raw_scores: Output of model.decision_function(X), shape (n_samples,) or (n_samples, 1).
        y: Binary labels (1.0 or -1.0), shape (n_samples,).
        random_state: Optional random state for the inner LogisticRegression.

    Returns:
        (A, B) such that calibrated_score = 1 / (1 + exp(-(A*raw + B))).
    """
    raw = np.asarray(raw_scores, dtype=np.float64).reshape(-1, 1)
    # Map labels to 0/1 for LogisticRegression
    y01 = np.where(np.asarray(y).ravel() > 0, 1, 0)
    platt = LogisticRegression(random_state=random_state, max_iter=1000)
    platt.fit(raw, y01)
    A = float(platt.coef_[0, 0])
    B = float(platt.intercept_[0])
    logger.info("platt calibration A=%.6g B=%.6g", A, B)
    return (A, B)


def apply_platt(raw: float | np.ndarray, A: float, B: float) -> float | np.ndarray:
    """Apply Platt scaling: calibrated_score = 1 / (1 + exp(-(A*raw + B)))."""
    z = np.asarray(raw, dtype=np.float64) * A + B
    # Clip to avoid overflow in exp
    z = np.clip(z, -500, 500)
    out = 1.0 / (1.0 + np.exp(-z))
    return float(out) if np.isscalar(raw) else out
