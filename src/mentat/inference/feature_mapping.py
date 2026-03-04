# Feature mapping: bridge between strategy spec feature names and runtime feature vectors.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FeatureMapping:
    """Maps strategy feature names to runtime feature vector indices."""

    strategy_name: str
    compatibility_version: str
    feature_names: list[str] = field(default_factory=list)
    feature_indices: dict[str, int] = field(default_factory=dict)
    normalization: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_name": self.strategy_name,
            "compatibility_version": self.compatibility_version,
            "feature_names": self.feature_names,
            "feature_indices": self.feature_indices,
            "normalization": self.normalization,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeatureMapping:
        return cls(
            strategy_name=data.get("strategy_name", ""),
            compatibility_version=data.get("compatibility_version", "1"),
            feature_names=data.get("feature_names", []),
            feature_indices=data.get("feature_indices", {}),
            normalization=data.get("normalization", {}),
        )


def build_feature_mapping(
    strategy_name: str,
    feature_names: list[str],
    compatibility_version: str = "1",
    normalization: dict[str, dict[str, float]] | None = None,
) -> FeatureMapping:
    """Build a FeatureMapping from a strategy's feature names."""
    indices = {name: i for i, name in enumerate(feature_names)}
    return FeatureMapping(
        strategy_name=strategy_name,
        compatibility_version=compatibility_version,
        feature_names=list(feature_names),
        feature_indices=indices,
        normalization=normalization or {},
    )


def validate_feature_mapping(
    mapping: FeatureMapping,
    available_features: list[str],
) -> tuple[bool, list[str]]:
    """Validate that all mapped features exist in available features.

    Returns:
        (is_valid, list_of_missing_features)
    """
    available_set = set(available_features)
    missing = [f for f in mapping.feature_names if f not in available_set]
    return (len(missing) == 0, missing)
