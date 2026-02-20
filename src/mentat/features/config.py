# Feature config artifact: names, order, normalization for Crank's FeaturePipe.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from mentat.features.pipeline import FEATURE_NAMES, WINDOW_LENGTH


def export_feature_config(
    path: str | Path,
    *,
    feature_names_list: Optional[list[str]] = None,
    normalization: Optional[dict[str, dict[str, float]]] = None,
    window_length: int = WINDOW_LENGTH,
) -> None:
    """Write feature config JSON for Crank (feature names, order, optional normalization).

    Args:
        path: Output file path (e.g. models/feature_config.json).
        feature_names_list: Feature names and order to write; default is FEATURE_NAMES.
        normalization: Optional per-feature stats, e.g. {"imbalance": {"mean": 0, "std": 0.5}}.
        window_length: Number of snapshots used per feature vector (for Crank's buffer).
    """
    names = feature_names_list if feature_names_list is not None else FEATURE_NAMES
    payload: dict[str, Any] = {
        "feature_names": names,
        "window_length": window_length,
    }
    if normalization:
        payload["normalization"] = normalization
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)


def load_feature_config(path: str | Path) -> dict[str, Any]:
    """Load feature config from JSON (e.g. produced by export_feature_config).

    Returns:
        Dict with keys: feature_names, window_length, and optionally normalization.
    """
    with open(path) as f:
        return json.load(f)
