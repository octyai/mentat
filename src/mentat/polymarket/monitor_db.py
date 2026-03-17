# Monitor database: SQLite persistence for quality history, alerts, analysis metadata.

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema
from mentat.db.sqlite_backend import SqliteBackend

logger = logging.getLogger(__name__)


class MonitorDB:
    """Database persistence for leader monitoring state.

    Accepts any ``DatabaseBackend`` (SQLite or PostgreSQL).  When no backend is
    provided a ``SqliteBackend`` is created internally and owned by this
    instance; it will be closed when :meth:`close` is called.

    Constructor priority:
    1. ``backend`` — used directly, not owned.
    2. ``pool``    — deprecated, emits a warning, ignored in favour of a new
                     ``SqliteBackend`` created from *db_path*.
    3. Neither     — creates ``SqliteBackend(db_path)``.
    """

    def __init__(
        self,
        db_path: str | Path = "monitor.db",
        *,
        backend: DatabaseBackend | None = None,
        pool: Any | None = None,
    ) -> None:
        self._db_path = str(db_path)

        if backend is not None:
            self._backend: DatabaseBackend = backend
            self._owns_backend = False
        else:
            if pool is not None:
                logger.warning(
                    "MonitorDB: 'pool' parameter is deprecated and ignored; "
                    "pass a DatabaseBackend via 'backend' instead."
                )
            self._backend = SqliteBackend(db_path)
            self._owns_backend = True

        self._backend.execute_script(get_schema("monitor", self._backend.dialect))
        logger.info("monitor db initialized: %s", self._db_path)

    def close(self) -> None:
        """Close the database connection (only when backend is owned internally)."""
        if self._owns_backend:
            self._backend.close()

    # ── Quality history ──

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
            "INSERT INTO quality_history (address, timestamp, score, grade, components_json)"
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
            " FROM quality_history"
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
                "components": json.loads(row["components_json"]),
            }
            for row in rows
        ]

    # ── Alerts ──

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
            "INSERT INTO alerts (address, timestamp, alert_type, severity, message)"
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
            " FROM alerts WHERE 1=1"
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
            "UPDATE alerts SET acknowledged = 1 WHERE id = %s",
            (alert_id,),
        )
        return affected > 0

    # ── Analysis metadata ──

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
            "INSERT INTO analysis_meta"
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
            " FROM analysis_meta"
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
