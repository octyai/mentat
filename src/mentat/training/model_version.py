"""Incremental model version management for online learning."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ModelVersion:
    """A versioned model snapshot."""
    base_version: str
    increment: int
    model: Any = None
    scaler: Any = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def version_string(self) -> str:
        return f"{self.base_version}.{self.increment}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version_string,
            "base_version": self.base_version,
            "increment": self.increment,
            "created_at": self.created_at,
            "metrics": self.metrics,
        }


class IncrementalVersionManager:
    """Manages incremental model versions with rollback support."""

    def __init__(self, base_version: str = "1.0") -> None:
        self.base_version = base_version
        self._versions: list[ModelVersion] = []
        self._current_increment = 0

    def register_version(
        self,
        model: Any,
        scaler: Any | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> ModelVersion:
        """Register a new model version."""
        self._current_increment += 1
        version = ModelVersion(
            base_version=self.base_version,
            increment=self._current_increment,
            model=model,
            scaler=scaler,
            metrics=metrics or {},
        )
        self._versions.append(version)
        logger.info("registered model version %s", version.version_string)
        return version

    def get_current(self) -> ModelVersion | None:
        """Get the current (latest) model version."""
        return self._versions[-1] if self._versions else None

    def get_version(self, increment: int) -> ModelVersion | None:
        """Get a specific version by increment number."""
        for v in self._versions:
            if v.increment == increment:
                return v
        return None

    def rollback(self, to_increment: int) -> ModelVersion | None:
        """Rollback to a specific version increment."""
        target = self.get_version(to_increment)
        if target is None:
            return None
        # Remove all versions after target
        self._versions = [v for v in self._versions if v.increment <= to_increment]
        self._current_increment = to_increment
        logger.info("rolled back to version %s", target.version_string)
        return target

    def list_versions(self) -> list[dict[str, Any]]:
        """List all versions."""
        return [v.to_dict() for v in self._versions]

    def compare_versions(self, inc_a: int, inc_b: int) -> dict[str, Any]:
        """Compare metrics between two versions."""
        va = self.get_version(inc_a)
        vb = self.get_version(inc_b)
        if va is None or vb is None:
            return {"error": "Version not found"}
        return {
            "version_a": va.to_dict(),
            "version_b": vb.to_dict(),
            "metric_diffs": {
                k: vb.metrics.get(k, 0) - va.metrics.get(k, 0)
                for k in set(va.metrics) | set(vb.metrics)
                if isinstance(va.metrics.get(k, 0), (int, float)) and isinstance(vb.metrics.get(k, 0), (int, float))
            },
        }
