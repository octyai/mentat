"""Feature lineage tracking."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)


class FeatureLineage:
    """Track source -> transformation -> output for features."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def record_lineage(
        self,
        feature_id: str,
        source_type: str,
        source_id: str = "",
        transformation: str = "",
    ) -> str:
        """Record lineage entry for a feature."""
        lineage_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        self._db.execute_write(
            """INSERT INTO feature_lineage (lineage_id, feature_id, source_type, source_id, transformation, created_at)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (lineage_id, feature_id, source_type, source_id, transformation, now),
        )
        return lineage_id

    def get_lineage(self, feature_id: str) -> list[dict[str, Any]]:
        """Get all lineage entries for a feature."""
        return self._db.execute(
            "SELECT * FROM feature_lineage WHERE feature_id=%s ORDER BY created_at",
            (feature_id,),
        )

    def get_lineage_graph(self, feature_id: str) -> dict[str, Any]:
        """Get lineage as a graph structure."""
        entries = self.get_lineage(feature_id)
        return {
            "feature_id": feature_id,
            "entries": entries,
            "depth": len(entries),
        }
