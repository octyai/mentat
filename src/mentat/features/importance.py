# Feature importance from linear model coefficients (and optional permutation importance).

from __future__ import annotations

from typing import Any


def compute_feature_importance(
    model: Any,
    feature_names: list[str],
) -> dict[str, float] | None:
    """Compute per-feature importance from model coefficients when available.

    Supports sklearn linear models with .coef_ (e.g. LogisticRegression, Ridge).
    Uses absolute value of coefficients so magnitude indicates importance;
    sign is lost. Returns None if the model has no coef_ attribute.

    Args:
        model: Fitted sklearn-style model (must have .coef_).
        feature_names: Ordered list of feature names (length must match coef_.size).

    Returns:
        Dict mapping feature name -> importance (>= 0), or None if not supported.
    """
    coef = getattr(model, "coef_", None)
    if coef is None:
        return None
    import numpy as np
    c = np.asarray(coef).ravel()
    if len(c) != len(feature_names):
        return None
    return {name: float(abs(c[i])) for i, name in enumerate(feature_names)}
