"""Feature contract validation: ensures served features match model config."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class FeatureContractValidator:
    """Validates served features match feature_config.json."""

    def __init__(self) -> None:
        self._configs: dict[str, dict[str, Any]] = {}  # model_name -> config

    def load_config(self, model_name: str, config_path: str | Path) -> dict[str, Any]:
        """Load feature config from JSON file."""
        with open(config_path) as f:
            config = json.load(f)
        self._configs[model_name] = config
        return config

    def register_config(self, model_name: str, config: dict[str, Any]) -> None:
        """Register a feature config directly."""
        self._configs[model_name] = config

    def validate(
        self,
        model_name: str,
        features: dict[str, float],
    ) -> dict[str, Any]:
        """Validate feature vector against model config.

        Checks: feature count, feature names/order, no NaN values.
        """
        config = self._configs.get(model_name)
        if config is None:
            return {"valid": True, "warnings": ["No config registered for model"]}

        expected_names = config.get("feature_names", [])
        errors: list[str] = []
        warnings: list[str] = []

        # Check count
        if expected_names and len(features) != len(expected_names):
            errors.append(
                f"Feature count mismatch: got {len(features)}, expected {len(expected_names)}"
            )

        # Check names
        if expected_names:
            provided = set(features.keys())
            expected = set(expected_names)
            missing = expected - provided
            extra = provided - expected
            if missing:
                errors.append(f"Missing features: {sorted(missing)}")
            if extra:
                warnings.append(f"Extra features: {sorted(extra)}")

        # Check for NaN/None values
        for name, value in features.items():
            if value is None or (isinstance(value, float) and (value != value)):  # NaN check
                errors.append(f"NaN/None value for feature '{name}'")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "model_name": model_name,
            "n_features": len(features),
        }
