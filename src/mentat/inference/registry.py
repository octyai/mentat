# Strategy registry: scan, list, get, update status of strategy artifacts.

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from mentat.inference.artifact import StrategyStatus, validate_status_transition

logger = logging.getLogger(__name__)


class StrategyRegistry:
    """Registry for strategy artifact bundles on disk."""

    def __init__(self, artifacts_dir: Path):
        self.artifacts_dir = Path(artifacts_dir)
        self._cache: dict[str, dict[str, Any]] = {}

    def scan(self) -> int:
        """Scan artifacts directory and populate cache. Returns count found."""
        self._cache.clear()
        if not self.artifacts_dir.is_dir():
            return 0
        count = 0
        for bundle_dir in sorted(self.artifacts_dir.iterdir()):
            if not bundle_dir.is_dir():
                continue
            bundle_json = bundle_dir / "bundle.json"
            spec_json = bundle_dir / "strategy_spec.json"
            if not bundle_json.is_file() or not spec_json.is_file():
                continue
            try:
                bundle_data = json.loads(bundle_json.read_text())
                spec_data = json.loads(spec_json.read_text())
            except (json.JSONDecodeError, OSError):
                continue
            if bundle_data.get("bundle_type") not in ("strategy_artifact", "strategy_inference"):
                continue
            strategy_id = bundle_dir.name
            self._cache[strategy_id] = {
                "id": strategy_id,
                "name": spec_data.get("name", strategy_id),
                "version": spec_data.get("version", "1.0.0"),
                "status": spec_data.get("status", "draft"),
                "compatibility_version": spec_data.get("compatibility_version", "1"),
                "path": str(bundle_dir),
                "bundle_type": bundle_data.get("bundle_type"),
                "created_at": bundle_data.get("created_at"),
                "spec": spec_data,
                "ab_role": spec_data.get("ab_role"),
            }
            count += 1
        logger.info("strategy registry scanned: %d strategies found", count)
        return count

    def list(self, status: str | None = None) -> list[dict[str, Any]]:
        """List all strategies, optionally filtered by status."""
        results = list(self._cache.values())
        if status:
            results = [s for s in results if s.get("status") == status]
        return results

    def get(self, strategy_id: str) -> dict[str, Any] | None:
        """Get a strategy by ID."""
        return self._cache.get(strategy_id)

    def update_status(self, strategy_id: str, new_status: str) -> dict[str, Any]:
        """Update strategy status with transition validation.

        Raises ValueError if transition is invalid or strategy not found.
        """
        entry = self._cache.get(strategy_id)
        if entry is None:
            raise ValueError(f"Strategy not found: {strategy_id}")

        current = entry["status"]
        if not validate_status_transition(current, new_status):
            raise ValueError(
                f"Invalid transition: {current} -> {new_status}"
            )

        # Update spec file on disk
        spec_path = Path(entry["path"]) / "strategy_spec.json"
        spec_data = json.loads(spec_path.read_text())
        spec_data["status"] = new_status
        spec_path.write_text(json.dumps(spec_data, indent=2))

        # Update cache
        entry["status"] = new_status
        entry["spec"]["status"] = new_status

        logger.info("strategy %s status updated: %s -> %s", strategy_id, current, new_status)
        return entry

    def set_ab_role(self, strategy_id: str, role: str) -> dict[str, Any]:
        """Set A/B testing role (champion/challenger/none) for a strategy.

        The ab_role is stored in strategy_spec.json on disk but NOT in the
        StrategySpec dataclass — preserves the Crank contract.

        Raises ValueError if strategy not found or invalid role.
        """
        if role not in ("champion", "challenger", "none"):
            raise ValueError(f"Invalid ab_role: {role}")
        entry = self._cache.get(strategy_id)
        if entry is None:
            raise ValueError(f"Strategy not found: {strategy_id}")

        # Update spec file on disk
        spec_path = Path(entry["path"]) / "strategy_spec.json"
        spec_data = json.loads(spec_path.read_text())
        if role == "none":
            spec_data.pop("ab_role", None)
        else:
            spec_data["ab_role"] = role
        spec_path.write_text(json.dumps(spec_data, indent=2))

        # Update cache
        entry["ab_role"] = role if role != "none" else None
        entry["spec"]["ab_role"] = role if role != "none" else None

        logger.info("strategy %s ab_role set to %s", strategy_id, role)
        return entry

    def list_by_role(self, role: str) -> list[dict[str, Any]]:
        """List strategies filtered by A/B role (champion/challenger)."""
        return [
            entry for entry in self._cache.values()
            if entry.get("ab_role") == role or entry.get("spec", {}).get("ab_role") == role
        ]
