"""Analysis registry: discover and run research analyses.

Mirrors the VenueRegistry pattern from mentat.venues.registry.
"""

from __future__ import annotations

import logging
from typing import Any

from mentat.research.common.analysis import Analysis

logger = logging.getLogger(__name__)

ANALYSIS_REGISTRY: dict[str, type[Analysis]] = {}


def register_analysis(name: str, analysis_cls: type[Analysis]) -> None:
    ANALYSIS_REGISTRY[name] = analysis_cls
    logger.info("research analysis registered: %s", name)


def get_analysis(name: str, **kwargs: Any) -> Analysis:
    cls = ANALYSIS_REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"Unknown analysis: {name!r}. Available: {list(ANALYSIS_REGISTRY.keys())}")
    return cls(**kwargs)


def list_analyses() -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for name, cls in sorted(ANALYSIS_REGISTRY.items()):
        try:
            instance = cls()
            result.append({"name": instance.name, "description": instance.description})
        except Exception:
            result.append({"name": name, "description": "failed to instantiate"})
    return result


def discover_and_register() -> int:
    """Auto-discover Analysis subclasses and register them. Returns count."""
    classes = Analysis.load()
    count = 0
    for cls in classes:
        try:
            instance = cls()
            if instance.name not in ANALYSIS_REGISTRY:
                register_analysis(instance.name, cls)
                count += 1
        except Exception:
            continue
    return count
