# Reputation database: SQLite persistence for leader reputation state and history.

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema
from mentat.db.sqlite_backend import SqliteBackend

logger = logging.getLogger(__name__)


class ReputationDB:
    """Database persistence for leader reputation state.

    Accepts any DatabaseBackend implementation (SQLite, PostgreSQL).
    When no backend or pool is supplied a SqliteBackend is created
    internally and owned by this instance.
    """

    def __init__(
        self,
        db_path: str | Path = "reputation.db",
        *,
        backend: DatabaseBackend | None = None,
        pool: Any | None = None,
    ) -> None:
        if backend is not None:
            self._backend = backend
            self._owns_backend = False
        elif pool is not None:
            logger.warning(
                "ReputationDB: 'pool' argument is deprecated and ignored; "
                "pass a DatabaseBackend via 'backend' instead. "
                "A new SqliteBackend will be created from db_path."
            )
            self._backend: DatabaseBackend = SqliteBackend(db_path)
            self._owns_backend = True
        else:
            self._backend = SqliteBackend(db_path)
            self._owns_backend = True

        self._backend.execute_script(get_schema("reputation", self._backend.dialect))
        logger.info("reputation db initialized (dialect=%s)", self._backend.dialect)

    def close(self) -> None:
        if self._owns_backend:
            self._backend.close()

    def save(self, reputation: Any) -> None:
        """Upsert a LeaderReputation and append latest history snapshot."""
        self._backend.execute(
            """INSERT INTO leader_reputation
               (leader_address, reputation_score, quality_score, reputation_grade,
                trend, trend_slope, decay_rate, regime_at_update, n_observations, last_updated)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
            self._backend.execute(
                """INSERT INTO reputation_history
                   (leader_address, reputation_score, quality_score, observation,
                    decay_rate, regime, recorded_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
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

    def load(self, leader_address: str) -> dict[str, Any] | None:
        """Load reputation state for a single leader."""
        return self._backend.fetch_one(
            "SELECT * FROM leader_reputation WHERE leader_address = %s",
            (leader_address,),
        )

    def list_all(self) -> list[dict[str, Any]]:
        """List all leader reputations."""
        return self._backend.fetch_all(
            "SELECT * FROM leader_reputation ORDER BY reputation_score DESC",
        )

    def get_history(
        self,
        leader_address: str,
        limit: int = 90,
    ) -> list[dict[str, Any]]:
        """Get reputation history for a leader, oldest first."""
        return self._backend.fetch_all(
            """SELECT reputation_score, quality_score, observation,
                      decay_rate, regime, recorded_at as ts
               FROM reputation_history
               WHERE leader_address = %s
               ORDER BY recorded_at ASC
               LIMIT %s""",
            (leader_address, limit),
        )

    def delete(self, leader_address: str) -> bool:
        """Delete reputation and history for a leader."""
        self._backend.execute(
            "DELETE FROM reputation_history WHERE leader_address = %s",
            (leader_address,),
        )
        rows_affected = self._backend.execute(
            "DELETE FROM leader_reputation WHERE leader_address = %s",
            (leader_address,),
        )
        return rows_affected > 0
