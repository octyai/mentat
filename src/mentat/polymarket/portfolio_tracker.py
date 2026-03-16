# Portfolio performance tracker: historical state persistence and realized metrics.

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)


@dataclass
class PortfolioSnapshot:
    """A point-in-time portfolio state."""

    snapshot_id: str
    timestamp: str
    weights: dict[str, float]
    expected_edge: float
    n_leaders: int
    source: str  # "optimize" | "rebalance" | "manual"
    rebalance_record_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "timestamp": self.timestamp,
            "weights": self.weights,
            "expected_edge": round(self.expected_edge, 6),
            "n_leaders": self.n_leaders,
            "source": self.source,
            "rebalance_record_id": self.rebalance_record_id,
        }


@dataclass
class PortfolioPerformance:
    """Aggregated portfolio performance metrics."""

    total_snapshots: int
    first_snapshot_at: str | None
    last_snapshot_at: str | None
    total_rebalances: int
    avg_leaders: float
    avg_expected_edge: float
    weight_stability: float  # mean absolute weight change between snapshots

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_snapshots": self.total_snapshots,
            "first_snapshot_at": self.first_snapshot_at,
            "last_snapshot_at": self.last_snapshot_at,
            "total_rebalances": self.total_rebalances,
            "avg_leaders": round(self.avg_leaders, 1),
            "avg_expected_edge": round(self.avg_expected_edge, 6),
            "weight_stability": round(self.weight_stability, 6),
        }


class PortfolioTracker:
    """Tracks portfolio state over time with SQLite persistence.

    Records snapshots on each optimize/rebalance and computes
    historical performance metrics.
    """

    def __init__(self, db_path: str = ":memory:"):
        self._lock = threading.Lock()
        self._db = self._init_db(db_path)

    def _init_db(self, db_path: str) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("""
            CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                snapshot_id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                weights TEXT NOT NULL,
                expected_edge REAL NOT NULL,
                n_leaders INTEGER NOT NULL,
                source TEXT NOT NULL,
                rebalance_record_id TEXT
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_snapshots_timestamp
            ON portfolio_snapshots(timestamp DESC)
        """)
        conn.commit()
        return conn

    def record_snapshot(
        self,
        weights: dict[str, float],
        expected_edge: float = 0.0,
        source: str = "optimize",
        rebalance_record_id: str | None = None,
    ) -> PortfolioSnapshot:
        """Record a portfolio snapshot."""
        snapshot = PortfolioSnapshot(
            snapshot_id=str(uuid4()),
            timestamp=datetime.now(timezone.utc).isoformat(),
            weights=weights,
            expected_edge=expected_edge,
            n_leaders=len(weights),
            source=source,
            rebalance_record_id=rebalance_record_id,
        )

        with self._lock:
            self._db.execute(
                """INSERT INTO portfolio_snapshots
                   (snapshot_id, timestamp, weights, expected_edge,
                    n_leaders, source, rebalance_record_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (snapshot.snapshot_id, snapshot.timestamp,
                 json.dumps(snapshot.weights), snapshot.expected_edge,
                 snapshot.n_leaders, snapshot.source,
                 snapshot.rebalance_record_id),
            )
            self._db.commit()

        return snapshot

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get recent portfolio snapshots."""
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM portfolio_snapshots ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()

        result = []
        for r in rows:
            d = dict(r)
            d["weights"] = json.loads(d["weights"])
            result.append(d)
        return result

    def get_performance(self) -> PortfolioPerformance:
        """Compute aggregated portfolio performance metrics."""
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM portfolio_snapshots ORDER BY timestamp ASC"
            ).fetchall()

        if not rows:
            return PortfolioPerformance(
                total_snapshots=0,
                first_snapshot_at=None,
                last_snapshot_at=None,
                total_rebalances=0,
                avg_leaders=0.0,
                avg_expected_edge=0.0,
                weight_stability=0.0,
            )

        total = len(rows)
        rebalances = sum(1 for r in rows if r["source"] == "rebalance")
        avg_leaders = sum(r["n_leaders"] for r in rows) / total
        avg_edge = sum(r["expected_edge"] for r in rows) / total

        # Weight stability: average absolute weight change between consecutive snapshots
        weight_changes: list[float] = []
        for i in range(1, len(rows)):
            prev_weights = json.loads(rows[i - 1]["weights"])
            curr_weights = json.loads(rows[i]["weights"])
            all_keys = set(prev_weights) | set(curr_weights)
            shift = sum(
                abs(curr_weights.get(k, 0.0) - prev_weights.get(k, 0.0))
                for k in all_keys
            )
            weight_changes.append(shift)

        weight_stability = (
            sum(weight_changes) / len(weight_changes) if weight_changes else 0.0
        )

        return PortfolioPerformance(
            total_snapshots=total,
            first_snapshot_at=rows[0]["timestamp"],
            last_snapshot_at=rows[-1]["timestamp"],
            total_rebalances=rebalances,
            avg_leaders=avg_leaders,
            avg_expected_edge=avg_edge,
            weight_stability=weight_stability,
        )

    def get_latest(self) -> dict[str, Any] | None:
        """Get the most recent snapshot."""
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM portfolio_snapshots ORDER BY timestamp DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["weights"] = json.loads(d["weights"])
        return d

    def close(self) -> None:
        """Close database connection."""
        if self._db:
            self._db.close()
