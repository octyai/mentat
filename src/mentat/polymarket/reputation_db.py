# Reputation database: SQLite persistence for leader reputation state and history.

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS leader_reputation (
    leader_address TEXT PRIMARY KEY,
    reputation_score REAL NOT NULL,
    quality_score REAL NOT NULL,
    reputation_grade TEXT NOT NULL,
    trend TEXT NOT NULL DEFAULT 'stable',
    trend_slope REAL NOT NULL DEFAULT 0.0,
    decay_rate REAL NOT NULL,
    regime_at_update TEXT,
    n_observations INTEGER NOT NULL DEFAULT 1,
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reputation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    leader_address TEXT NOT NULL,
    reputation_score REAL NOT NULL,
    quality_score REAL NOT NULL,
    observation REAL NOT NULL,
    decay_rate REAL NOT NULL,
    regime TEXT,
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (leader_address) REFERENCES leader_reputation(leader_address)
);

CREATE INDEX IF NOT EXISTS idx_rep_hist_addr ON reputation_history(leader_address);
CREATE INDEX IF NOT EXISTS idx_rep_hist_ts ON reputation_history(recorded_at);
"""


class ReputationDB:
    """SQLite database for leader reputation state.

    Uses WAL mode and check_same_thread=False for concurrent access.
    """

    def __init__(self, db_path: str | Path = "reputation.db") -> None:
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(
            self._db_path,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        if self._db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        logger.info("reputation db initialized: %s", self._db_path)

    def close(self) -> None:
        self._conn.close()

    def save(self, reputation: Any) -> None:
        """Upsert a LeaderReputation and append latest history snapshot."""
        self._conn.execute(
            """INSERT INTO leader_reputation
               (leader_address, reputation_score, quality_score, reputation_grade,
                trend, trend_slope, decay_rate, regime_at_update, n_observations, last_updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(leader_address) DO UPDATE SET
                   reputation_score = excluded.reputation_score,
                   quality_score = excluded.quality_score,
                   reputation_grade = excluded.reputation_grade,
                   trend = excluded.trend,
                   trend_slope = excluded.trend_slope,
                   decay_rate = excluded.decay_rate,
                   regime_at_update = excluded.regime_at_update,
                   n_observations = excluded.n_observations,
                   last_updated = excluded.last_updated""",
            (
                reputation.leader_address,
                reputation.reputation_score,
                reputation.quality_score,
                reputation.reputation_grade,
                reputation.trend,
                reputation.trend_slope,
                reputation.decay_rate,
                reputation.regime_at_update,
                reputation.n_observations,
                reputation.last_updated,
            ),
        )

        # Append the latest history entry (last one in history list)
        if reputation.history:
            latest = reputation.history[-1]
            self._conn.execute(
                """INSERT INTO reputation_history
                   (leader_address, reputation_score, quality_score, observation,
                    decay_rate, regime, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    reputation.leader_address,
                    latest["reputation_score"],
                    latest["quality_score"],
                    latest["observation"],
                    latest["decay_rate"],
                    latest.get("regime"),
                    latest["ts"],
                ),
            )

        self._conn.commit()

    def load(self, leader_address: str) -> dict[str, Any] | None:
        """Load reputation state for a single leader."""
        row = self._conn.execute(
            "SELECT * FROM leader_reputation WHERE leader_address = ?",
            (leader_address,),
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def list_all(self) -> list[dict[str, Any]]:
        """List all leader reputations."""
        rows = self._conn.execute(
            "SELECT * FROM leader_reputation ORDER BY reputation_score DESC",
        ).fetchall()
        return [dict(r) for r in rows]

    def get_history(
        self,
        leader_address: str,
        limit: int = 90,
    ) -> list[dict[str, Any]]:
        """Get reputation history for a leader, oldest first."""
        rows = self._conn.execute(
            """SELECT reputation_score, quality_score, observation,
                      decay_rate, regime, recorded_at as ts
               FROM reputation_history
               WHERE leader_address = ?
               ORDER BY recorded_at ASC
               LIMIT ?""",
            (leader_address, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def delete(self, leader_address: str) -> bool:
        """Delete reputation and history for a leader."""
        self._conn.execute(
            "DELETE FROM reputation_history WHERE leader_address = ?",
            (leader_address,),
        )
        cursor = self._conn.execute(
            "DELETE FROM leader_reputation WHERE leader_address = ?",
            (leader_address,),
        )
        self._conn.commit()
        return cursor.rowcount > 0
