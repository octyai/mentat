"""Point-in-time feature retrieval with no look-ahead guarantee."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


class FeatureRetrieval:
    """Point-in-time correct feature retrieval."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def get_point_in_time(
        self,
        entity_id: str,
        feature_names: list[str],
        as_of_ms: int,
    ) -> dict[str, float | None]:
        """Retrieve latest feature values at or before as_of_ms (no look-ahead).

        For each feature: SELECT value WHERE entity_id=%s AND feature_name=%s AND timestamp_ms <= as_of_ms
        ORDER BY timestamp_ms DESC LIMIT 1
        """
        result: dict[str, float | None] = {}
        for fname in feature_names:
            rows = self._db.execute(
                """SELECT fv.value FROM feature_values fv
                   JOIN feature_definitions fd ON fv.feature_id = fd.feature_id
                   WHERE fv.entity_id = %s AND fd.name = %s AND fv.timestamp_ms <= %s
                   ORDER BY fv.timestamp_ms DESC LIMIT 1""",
                (entity_id, fname, as_of_ms),
            )
            result[fname] = rows[0]["value"] if rows else None
        return result

    def get_range(
        self,
        entity_id: str,
        feature_names: list[str],
        start_ms: int,
        end_ms: int,
    ) -> list[dict[str, Any]]:
        """Retrieve feature values in a time range."""
        results = []
        for fname in feature_names:
            rows = self._db.execute(
                """SELECT fv.timestamp_ms, fv.value FROM feature_values fv
                   JOIN feature_definitions fd ON fv.feature_id = fd.feature_id
                   WHERE fv.entity_id = %s AND fd.name = %s AND fv.timestamp_ms BETWEEN %s AND %s
                   ORDER BY fv.timestamp_ms""",
                (entity_id, fname, start_ms, end_ms),
            )
            for r in rows:
                results.append({
                    "feature_name": fname,
                    "timestamp_ms": r["timestamp_ms"],
                    "value": r["value"],
                })
        return results

    def get_feature_matrix(
        self,
        entity_id: str,
        feature_names: list[str],
        timestamps_ms: list[int],
    ) -> list[dict[str, Any]]:
        """Build a feature matrix at specified timestamps (point-in-time correct)."""
        matrix = []
        for ts in timestamps_ms:
            row = self.get_point_in_time(entity_id, feature_names, ts)
            row["timestamp_ms"] = ts
            matrix.append(row)
        return matrix

    def store_values(
        self,
        feature_id: str,
        entity_id: str,
        values: list[tuple[int, float]],
    ) -> int:
        """Store feature values: list of (timestamp_ms, value)."""
        params = [(feature_id, entity_id, ts, val) for ts, val in values]
        return self._db.executemany(
            "INSERT INTO feature_values (feature_id, entity_id, timestamp_ms, value) VALUES (%s, %s, %s, %s)",
            params,
        )
