"""Discovery database: PostgreSQL persistence for discovered leaders and scan runs."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)


class DiscoveryDB:
    """Database persistence for leader discovery audit trail."""

    def __init__(self, backend: DatabaseBackend) -> None:
        self._backend = backend
        self._backend.execute_script(get_schema("discovery", self._backend.dialect))
        logger.info("discovery db initialized (dialect=%s)", self._backend.dialect)

    def close(self) -> None:
        pass  # Backend lifecycle managed by caller

    def upsert_candidate(
        self,
        leader_address: str,
        venue: str,
        quality_score: float,
        win_rate: float | None = None,
        n_trades: int | None = None,
        total_pnl: float | None = None,
        avg_trade_size: float | None = None,
        crawler_source: str = "polymarket_leaderboard",
        discovered_at_ms: int = 0,
        discovery_confidence: float | None = None,
        reputation_initialized: bool = False,
    ) -> str:
        """Upsert a discovered leader. Returns discovery_id."""
        discovery_id = f"disc-{uuid.uuid4().hex[:12]}"
        self._backend.execute(
            """INSERT INTO mentat.discovered_leaders
               (discovery_id, leader_address, venue, quality_score, win_rate,
                n_trades, total_pnl, avg_trade_size, crawler_source,
                discovered_at_ms, discovery_confidence, reputation_initialized)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (leader_address, venue) DO UPDATE SET
                   quality_score = excluded.quality_score,
                   win_rate = excluded.win_rate,
                   n_trades = excluded.n_trades,
                   total_pnl = excluded.total_pnl,
                   avg_trade_size = excluded.avg_trade_size,
                   discovered_at_ms = excluded.discovered_at_ms,
                   discovery_confidence = excluded.discovery_confidence,
                   reputation_initialized = excluded.reputation_initialized""",
            (discovery_id, leader_address, venue, quality_score, win_rate,
             n_trades, total_pnl, avg_trade_size, crawler_source,
             discovered_at_ms, discovery_confidence, reputation_initialized),
        )
        return discovery_id

    def get_candidate(self, leader_address: str, venue: str = "polymarket") -> dict[str, Any] | None:
        """Fetch a single discovered leader row."""
        return self._backend.fetch_one(
            "SELECT * FROM mentat.discovered_leaders WHERE leader_address = %s AND venue = %s",
            (leader_address, venue),
        )

    def list_candidates(
        self,
        venue: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List discovered leaders, most recent first."""
        if venue:
            return self._backend.fetch_all(
                "SELECT * FROM mentat.discovered_leaders WHERE venue = %s ORDER BY discovered_at_ms DESC LIMIT %s",
                (venue, limit),
            )
        return self._backend.fetch_all(
            "SELECT * FROM mentat.discovered_leaders ORDER BY discovered_at_ms DESC LIMIT %s",
            (limit,),
        )

    def is_known(self, leader_address: str, venue: str = "polymarket") -> bool:
        """Return True if the leader has already been discovered."""
        row = self._backend.fetch_one(
            "SELECT 1 FROM mentat.discovered_leaders WHERE leader_address = %s AND venue = %s",
            (leader_address, venue),
        )
        return row is not None

    def record_run(
        self,
        run_id: str,
        duration_ms: float,
        venues_scanned: list[str],
        candidates_found: int,
        new_leaders_count: int,
        errors: dict[str, str] | None = None,
    ) -> None:
        """Append a discovery run log entry."""
        self._backend.execute(
            """INSERT INTO timeseries.discovery_run_log
               (run_id, run_at, duration_ms, venues_scanned,
                candidates_found, new_leaders_count, errors_json)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (run_id, datetime.now(timezone.utc).isoformat(),
             duration_ms, json.dumps(venues_scanned),
             candidates_found, new_leaders_count,
             json.dumps(errors) if errors else None),
        )

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        """List recent discovery run log entries, newest first."""
        return self._backend.fetch_all(
            "SELECT * FROM timeseries.discovery_run_log ORDER BY run_at DESC LIMIT %s",
            (limit,),
        )
