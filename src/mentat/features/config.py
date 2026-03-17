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
    research_entity_id: Optional[str] = None,
    research_feature_names: Optional[list[str]] = None,
) -> None:
    """Write feature config JSON for Crank (feature names, order, optional normalization).

    Args:
        path: Output file path (e.g. models/feature_config.json).
        feature_names_list: Feature names and order to write; default is FEATURE_NAMES.
        normalization: Optional per-feature stats, e.g. {"imbalance": {"mean": 0, "std": 0.5}}.
        window_length: Number of snapshots used per feature vector (for Crank's buffer).
        research_entity_id: Entity ID for research features (e.g. "polymarket").
        research_feature_names: Ordered list of research feature names to append to the
            feature vector before ONNX inference (Phase 18C).
    """
    names = feature_names_list if feature_names_list is not None else FEATURE_NAMES
    payload: dict[str, Any] = {
        "feature_names": names,
        "window_length": window_length,
    }
    if normalization:
        payload["normalization"] = normalization
    if research_feature_names:
        payload["research_features"] = {
            "entity_id": research_entity_id or "polymarket",
            "feature_names": research_feature_names,
        }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)


def get_research_feature_names(entity_id: str = "polymarket") -> list[str]:
    """Get the fully qualified research feature names for a venue.

    These are the names Crank uses to index the feature vector extension.
    Example: ["research.polymarket.brier_score", "research.polymarket.ece", ...]
    """
    try:
        from mentat.polymarket.research_context import VENUE_FEATURE_KEYS
    except ImportError:
        return []
    keys = VENUE_FEATURE_KEYS.get(entity_id, [])
    return [f"research.{entity_id}.{k}" for k in keys]


def load_feature_config(path: str | Path) -> dict[str, Any]:
    """Load feature config from JSON (e.g. produced by export_feature_config).

    Returns:
        Dict with keys: feature_names, window_length, and optionally normalization.
    """
    with open(path) as f:
        return json.load(f)
