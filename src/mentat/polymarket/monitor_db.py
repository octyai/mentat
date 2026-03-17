# Monitor database: SQLite persistence for quality history, alerts, analysis metadata.

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mentat.execution.pool import ConnectionPool

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS quality_history (
    address TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    score REAL NOT NULL,
    grade TEXT NOT NULL,
    components_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    address TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS analysis_meta (
    address TEXT PRIMARY KEY,
    last_analyzed_at TEXT NOT NULL,
    primary_family TEXT,
    primary_confidence REAL,
    mean_edge REAL,
    n_trades INTEGER
);
"""


class MonitorDB:
    """SQLite database for leader monitoring state.

    Uses ConnectionPool for thread-safe concurrent access.
    Supports in-memory databases via ``:memory:``.
    """

    def __init__(self, db_path: str | Path = "monitor.db", *, pool: ConnectionPool | None = None) -> None:
        self._db_path = str(db_path)
        self._pool = pool
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._ensure_tables()
        logger.info("monitor db initialized: %s", self._db_path)

    def _get_conn(self) -> sqlite3.Connection:
        if self._pool is not None:
            return self._pool.get_connection()
        self._lock.acquire()
        if self._conn is None:
            self._conn = sqlite3.connect(
                self._db_path, check_same_thread=False, timeout=5.0,
            )
            self._conn.row_factory = sqlite3.Row
            if self._db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA busy_timeout=5000")
        return self._conn

    def _return_conn(self, conn: sqlite3.Connection) -> None:
        if self._pool is not None:
            self._pool.return_connection(conn)
        else:
            self._lock.release()

    def _ensure_tables(self) -> None:
        conn = self._get_conn()
        try:
            conn.executescript(_SCHEMA)
            conn.commit()
        finally:
            self._return_conn(conn)

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None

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
        conn = self._get_conn()
        try:
            conn.execute(
                "INSERT INTO quality_history (address, timestamp, score, grade, components_json) VALUES (?, ?, ?, ?, ?)",
                (address, ts, score, grade, json.dumps(components)),
            )
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_quality_history(
        self,
        address: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get quality history for a leader, newest first."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT address, timestamp, score, grade, components_json FROM quality_history WHERE address = ? ORDER BY timestamp DESC LIMIT ?",
                (address, limit),
            ).fetchall()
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
        finally:
            self._return_conn(conn)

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
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                "INSERT INTO alerts (address, timestamp, alert_type, severity, message) VALUES (?, ?, ?, ?, ?)",
                (address, ts, alert_type, severity, message),
            )
            conn.commit()
            return cursor.lastrowid  # type: ignore[return-value]
        finally:
            self._return_conn(conn)

    def get_alerts(
        self,
        address: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get alerts, optionally filtered by address and/or timestamp."""
        conn = self._get_conn()
        try:
            query = "SELECT id, address, timestamp, alert_type, severity, message, acknowledged FROM alerts WHERE 1=1"
            params: list[Any] = []

            if address is not None:
                query += " AND address = ?"
                params.append(address)
            if since is not None:
                query += " AND timestamp >= ?"
                params.append(since)

            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)

            rows = conn.execute(query, params).fetchall()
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
        finally:
            self._return_conn(conn)

    def acknowledge_alert(self, alert_id: int) -> bool:
        """Acknowledge an alert by ID. Returns True if updated."""
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                "UPDATE alerts SET acknowledged = 1 WHERE id = ?",
                (alert_id,),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            self._return_conn(conn)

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
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT INTO analysis_meta (address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(address) DO UPDATE SET
                       last_analyzed_at = excluded.last_analyzed_at,
                       primary_family = excluded.primary_family,
                       primary_confidence = excluded.primary_confidence,
                       mean_edge = excluded.mean_edge,
                       n_trades = excluded.n_trades""",
                (address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades),
            )
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_analysis_meta(self, address: str) -> dict[str, Any] | None:
        """Get analysis metadata for a leader. Returns None if not found."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades FROM analysis_meta WHERE address = ?",
                (address,),
            ).fetchone()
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
        finally:
            self._return_conn(conn)
