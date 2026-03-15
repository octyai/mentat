"""Feature normalization using model-specific StandardScaler parameters."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


class FeatureNormalizer:
    """Apply StandardScaler normalization from saved model parameters."""

    def __init__(self) -> None:
        self._params: dict[str, dict[str, Any]] = {}  # model_name -> {mean, std}

    def register_params(
        self,
        model_name: str,
        feature_names: list[str],
        mean: list[float],
        std: list[float],
    ) -> None:
        """Register normalization parameters for a model."""
        self._params[model_name] = {
            "feature_names": feature_names,
            "mean": np.array(mean),
            "std": np.array(std),
        }

    def normalize(
        self,
        model_name: str,
        features: dict[str, float],
    ) -> dict[str, float]:
        """Normalize features using registered model parameters."""
        params = self._params.get(model_name)
        if params is None:
            return features  # No normalization registered

        names = params["feature_names"]
        mean = params["mean"]
        std = params["std"]

        result = {}
        for i, name in enumerate(names):
            if name in features:
                s = std[i] if std[i] > 1e-10 else 1.0
                result[name] = (features[name] - mean[i]) / s
            else:
                result[name] = 0.0  # Missing feature -> 0 (post-normalization)

        return result

    def has_params(self, model_name: str) -> bool:
        return model_name in self._params
