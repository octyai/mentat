# Training data collection for ML leader classification.

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Families
FAMILIES = ["directional", "breakout", "mean_reversion", "barrier_range"]
FAMILY_TO_INT = {f: i for i, f in enumerate(FAMILIES)}
INT_TO_FAMILY = {i: f for i, f in enumerate(FAMILIES)}


def collect_weak_labels(bundles_dir: Path) -> list[dict[str, Any]]:
    """Collect weak labels from existing POLYMARKET_EDGE bundles.

    Each bundle's leader_classification.json provides a heuristic label.
    Returns list of dicts with 'address' (bundle dir name), 'label', 'confidence', 'features'.
    """
    bundles_dir = Path(bundles_dir)
    records: list[dict[str, Any]] = []

    if not bundles_dir.is_dir():
        return records

    for bundle_dir in sorted(bundles_dir.iterdir()):
        if not bundle_dir.is_dir():
            continue

        # Check this is a polymarket edge bundle
        bundle_json = bundle_dir / "bundle.json"
        if not bundle_json.is_file():
            continue
        try:
            meta = json.loads(bundle_json.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if meta.get("bundle_type") != "polymarket_edge":
            continue

        # Load classification
        cls_path = bundle_dir / "leader_classification.json"
        if not cls_path.is_file():
            continue
        try:
            cls_data = json.loads(cls_path.read_text())
        except (json.JSONDecodeError, OSError):
            continue

        family = cls_data.get("primary_family", "")
        if family not in FAMILIES:
            continue

        confidence = cls_data.get("primary_confidence", 0.0)
        leader_features = cls_data.get("leader_features", {})

        records.append({
            "address": bundle_dir.name,
            "label": family,
            "label_int": FAMILY_TO_INT[family],
            "confidence": confidence,
            "features": leader_features,
        })

    logger.info("collected %d weak labels from bundles", len(records))
    return records


def load_manual_overrides(overrides_path: Path) -> dict[str, str]:
    """Load manual label overrides from a JSON file.

    Format: {"address": "family_name", ...}
    """
    overrides_path = Path(overrides_path)
    if not overrides_path.is_file():
        return {}
    try:
        data = json.loads(overrides_path.read_text())
        return {k: v for k, v in data.items() if isinstance(v, str) and v in FAMILIES}
    except (json.JSONDecodeError, OSError):
        return {}
