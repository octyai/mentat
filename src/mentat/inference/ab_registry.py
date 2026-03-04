# A/B test result registry: save, scan, list, get, delete A/B test results.

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ABTestRegistry:
    """Registry for A/B test results on disk (flat JSON files)."""

    def __init__(self, ab_tests_dir: Path):
        self.ab_tests_dir = Path(ab_tests_dir)
        self._cache: dict[str, dict[str, Any]] = {}

    def save(self, test_id: str, result: dict[str, Any]) -> Path:
        """Save an A/B test result to disk."""
        self.ab_tests_dir.mkdir(parents=True, exist_ok=True)
        path = self.ab_tests_dir / f"{test_id}.json"
        path.write_text(json.dumps(result, indent=2, default=str))
        self._cache[test_id] = result
        logger.info("ab_registry saved test_id=%s", test_id)
        return path

    def scan(self) -> int:
        """Scan directory and populate cache. Returns count found."""
        self._cache.clear()
        if not self.ab_tests_dir.is_dir():
            return 0
        count = 0
        for f in sorted(self.ab_tests_dir.iterdir()):
            if not f.is_file() or not f.name.endswith(".json"):
                continue
            try:
                data = json.loads(f.read_text())
                test_id = data.get("test_id", f.stem)
                self._cache[test_id] = data
                count += 1
            except (json.JSONDecodeError, OSError):
                continue
        logger.info("ab_registry scanned: %d results found", count)
        return count

    def list(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        """List all A/B test results (summary view)."""
        items = list(self._cache.values())
        # Sort by test_id descending (newest first assuming UUID or timestamp)
        items.sort(key=lambda x: x.get("test_id", ""), reverse=True)
        return items[offset:offset + limit]

    def get(self, test_id: str) -> dict[str, Any] | None:
        """Get a specific A/B test result by ID."""
        return self._cache.get(test_id)

    def delete(self, test_id: str) -> bool:
        """Delete an A/B test result."""
        path = self.ab_tests_dir / f"{test_id}.json"
        if path.is_file():
            path.unlink()
        removed = self._cache.pop(test_id, None)
        if removed is not None:
            logger.info("ab_registry deleted test_id=%s", test_id)
            return True
        return False
