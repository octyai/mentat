# Monitor database: PostgreSQL persistence for quality history, alerts, analysis metadata.

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)


class MonitorDB:
    """Database persistence for leader monitoring state.

    Requires a ``DatabaseBackend`` instance (PostgreSQL).
    """

    def __init__(self, backend: DatabaseBackend) -> None:
        self._backend = backend
        self._backend.execute_script(get_schema("monitor", self._backend.dialect))
        logger.info("monitor db initialized (dialect=%s)", self._backend.dialect)

    def close(self) -> None:
        pass  # Backend lifecycle is managed by the caller

    # -- Quality history --

    def record_quality(
        self,
        address: str,
        score: float,
        grade: str,
        components: dict[str, float],
        timestamp: str | None = None,
    ) -> None:
        """Record a quality score snapshot."""
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        self._backend.execute(
            "INSERT INTO timeseries.quality_history (address, timestamp, score, grade, components_json)"
            " VALUES (%s, %s, %s, %s, %s)",
            (address, ts, score, grade, json.dumps(components)),
        )

    def get_quality_history(
        self,
        address: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get quality history for a leader, newest first."""
        rows = self._backend.fetch_all(
            "SELECT address, timestamp, score, grade, components_json"
            " FROM timeseries.quality_history"
            " WHERE address = %s"
            " ORDER BY timestamp DESC"
            " LIMIT %s",
            (address, limit),
        )
        return [
            {
                "address": row["address"],
                "timestamp": row["timestamp"],
                "score": row["score"],
                "grade": row["grade"],
                "components": json.loads(row["components_json"]) if isinstance(row["components_json"], str) else row["components_json"],
            }
            for row in rows
        ]

    # -- Alerts --

    def record_alert(
        self,
        address: str,
        alert_type: str,
        severity: str,
        message: str,
        timestamp: str | None = None,
    ) -> int:
        """Record an alert. Returns the alert ID."""
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        row = self._backend.fetch_one(
            "INSERT INTO timeseries.alerts (address, timestamp, alert_type, severity, message)"
            " VALUES (%s, %s, %s, %s, %s)"
            " RETURNING id",
            (address, ts, alert_type, severity, message),
        )
        if row is None:
            raise RuntimeError("INSERT INTO alerts did not return an id")
        return int(row["id"])

    def get_alerts(
        self,
        address: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get alerts, optionally filtered by address and/or timestamp."""
        query = (
            "SELECT id, address, timestamp, alert_type, severity, message, acknowledged"
            " FROM timeseries.alerts WHERE 1=1"
        )
        params: list[Any] = []

        if address is not None:
            query += " AND address = %s"
            params.append(address)
        if since is not None:
            query += " AND timestamp >= %s"
            params.append(since)

        query += " ORDER BY timestamp DESC LIMIT %s"
        params.append(limit)

        rows = self._backend.fetch_all(query, tuple(params))
        return [
            {
                "id": row["id"],
                "address": row["address"],
                "timestamp": row["timestamp"],
                "alert_type": row["alert_type"],
                "severity": row["severity"],
                "message": row["message"],
                "acknowledged": bool(row["acknowledged"]),
            }
            for row in rows
        ]

    def acknowledge_alert(self, alert_id: int) -> bool:
        """Acknowledge an alert by ID. Returns True if updated."""
        affected = self._backend.execute(
            "UPDATE timeseries.alerts SET acknowledged = TRUE WHERE id = %s",
            (alert_id,),
        )
        return affected > 0

    # -- Analysis metadata --

    def update_analysis_meta(
        self,
        address: str,
        last_analyzed_at: str,
        primary_family: str | None = None,
        primary_confidence: float | None = None,
        mean_edge: float | None = None,
        n_trades: int | None = None,
    ) -> None:
        """Upsert analysis metadata for a leader."""
        self._backend.execute(
            "INSERT INTO mentat.analysis_meta"
            " (address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades)"
            " VALUES (%s, %s, %s, %s, %s, %s)"
            " ON CONFLICT(address) DO UPDATE SET"
            "     last_analyzed_at = excluded.last_analyzed_at,"
            "     primary_family = excluded.primary_family,"
            "     primary_confidence = excluded.primary_confidence,"
            "     mean_edge = excluded.mean_edge,"
            "     n_trades = excluded.n_trades",
            (address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades),
        )

    def get_analysis_meta(self, address: str) -> dict[str, Any] | None:
        """Get analysis metadata for a leader. Returns None if not found."""
        row = self._backend.fetch_one(
            "SELECT address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades"
            " FROM mentat.analysis_meta"
            " WHERE address = %s",
            (address,),
        )
        if row is None:
            return None
        return {
            "address": row["address"],
            "last_analyzed_at": row["last_analyzed_at"],
            "primary_family": row["primary_family"],
            "primary_confidence": row["primary_confidence"],
            "mean_edge": row["mean_edge"],
            "n_trades": row["n_trades"],
        }
