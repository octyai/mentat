# Automated leader discovery pipeline: wraps crawler for scheduler integration.

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class DiscoveryStatus:
    """Current state of the discovery pipeline."""

    running: bool = False
    last_scan_at: str | None = None
    scan_duration_secs: float = 0.0
    candidates_found: int = 0
    candidates_passing: int = 0
    candidates_flagged: int = 0
    scan_source: str = ""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "last_scan_at": self.last_scan_at,
            "scan_duration_secs": self.scan_duration_secs,
            "candidates_found": self.candidates_found,
            "candidates_passing": self.candidates_passing,
            "candidates_flagged": self.candidates_flagged,
            "scan_source": self.scan_source,
            "error": self.error,
        }


@dataclass
class DiscoveryCandidate:
    """A discovered leader candidate summary."""

    address: str
    handle: str
    venue: str
    quality_score: float
    quality_grade: str
    recommendation: str
    pnl_usd: float
    win_rate: float
    n_trades: int
    discovered_at: str
    strategy_family: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "handle": self.handle,
            "venue": self.venue,
            "quality_score": self.quality_score,
            "quality_grade": self.quality_grade,
            "recommendation": self.recommendation,
            "pnl_usd": round(self.pnl_usd, 2),
            "win_rate": round(self.win_rate, 4),
            "n_trades": self.n_trades,
            "discovered_at": self.discovered_at,
            "strategy_family": self.strategy_family,
        }


class DiscoveryPipeline:
    """Manages automated leader discovery with event bus integration.

    Wraps the existing crawler and integrates with:
    - EventBus: emits LEADER_DISCOVERED events for new candidates
    - ReputationEngine: auto-creates initial reputation for qualifying candidates
    - Prometheus: tracks candidates_total counter
    """

    def __init__(self, min_quality: float = 40.0, max_candidates: int = 200, db: Any = None):
        self._lock = threading.Lock()
        self._status = DiscoveryStatus()
        self._candidates: list[DiscoveryCandidate] = []
        self._known_addresses: set[str] = set()
        self.min_quality = min_quality
        self.max_candidates = max_candidates
        self._db = db
        # Bootstrap known addresses from DB to survive restarts
        if db is not None:
            try:
                for row in db.list_candidates(limit=10000):
                    self._known_addresses.add(row["leader_address"])
                logger.info(
                    "discovery pipeline loaded %d known addresses from DB",
                    len(self._known_addresses),
                )
            except Exception:
                logger.warning("failed to load known addresses from discovery DB", exc_info=True)

    @property
    def status(self) -> DiscoveryStatus:
        with self._lock:
            return DiscoveryStatus(**self._status.to_dict())

    @property
    def candidates(self) -> list[DiscoveryCandidate]:
        with self._lock:
            return list(self._candidates)

    def run_scan(self) -> DiscoveryStatus:
        """Execute one discovery scan cycle.

        Calls the crawler, processes results, emits events for new candidates,
        and initializes reputation for qualifying leaders.
        """
        with self._lock:
            if self._status.running:
                return self._status
            self._status.running = True
            self._status.error = None

        start = time.monotonic()
        now_iso = datetime.now(timezone.utc).isoformat()

        try:
            from mentat.polymarket.crawler import run_crawler
            result = run_crawler()

            new_candidates: list[DiscoveryCandidate] = []
            for candidate in result.candidates:
                if candidate.quality_score < self.min_quality:
                    continue

                dc = DiscoveryCandidate(
                    address=candidate.wallet,
                    handle=candidate.handle,
                    venue="polymarket",
                    quality_score=candidate.quality_score,
                    quality_grade=candidate.quality_grade,
                    recommendation=candidate.recommendation,
                    pnl_usd=candidate.pnl_usd,
                    win_rate=candidate.win_rate,
                    n_trades=candidate.total_trades,
                    discovered_at=now_iso,
                    strategy_family=candidate.strategy_family,
                )
                new_candidates.append(dc)

            # Identify truly new candidates
            newly_discovered = [
                c for c in new_candidates
                if c.address not in self._known_addresses
            ]

            elapsed = time.monotonic() - start

            with self._lock:
                # Update known set
                for c in new_candidates:
                    self._known_addresses.add(c.address)

                # Replace candidate list (keep most recent)
                self._candidates = new_candidates[:self.max_candidates]

                self._status = DiscoveryStatus(
                    running=False,
                    last_scan_at=now_iso,
                    scan_duration_secs=round(elapsed, 1),
                    candidates_found=result.total_evaluated,
                    candidates_passing=len(new_candidates),
                    candidates_flagged=result.total_flagged,
                    scan_source=result.scan_source,
                )

            # Persist candidates to DB
            if self._db is not None:
                import time as _time
                now_ms = int(_time.time() * 1000)
                for c in new_candidates:
                    try:
                        self._db.upsert_candidate(
                            leader_address=c.address,
                            venue=c.venue,
                            quality_score=c.quality_score,
                            win_rate=c.win_rate,
                            n_trades=c.n_trades,
                            total_pnl=c.pnl_usd,
                            crawler_source="polymarket_leaderboard",
                            discovered_at_ms=now_ms,
                            reputation_initialized=c.recommendation in ("strong_copy", "copy"),
                        )
                    except Exception as exc:
                        logger.warning("failed to persist candidate %s: %s", c.address, exc)

            # Emit events and init reputation for new candidates
            self._process_new_candidates(newly_discovered)

            # Record run in DB
            if self._db is not None:
                import uuid as _uuid
                try:
                    self._db.record_run(
                        run_id=f"run-{_uuid.uuid4().hex[:12]}",
                        duration_ms=elapsed * 1000,
                        venues_scanned=["polymarket"],
                        candidates_found=result.total_evaluated,
                        new_leaders_count=len(newly_discovered),
                    )
                except Exception as exc:
                    logger.warning("failed to record discovery run: %s", exc)

            # Publish results to Dragonfly
            try:
                from mentat.polymarket.crawler import publish_result
                publish_result(result)
            except Exception as exc:
                logger.warning("discovery scan: dragonfly publish failed: %s", exc)

            # Prometheus
            try:
                from mentat.api.prometheus import DISCOVERY_CANDIDATES
                DISCOVERY_CANDIDATES.inc(len(new_candidates))
            except Exception:
                pass

            logger.info(
                "discovery scan complete: %d candidates, %d new, %.1fs",
                len(new_candidates), len(newly_discovered), elapsed,
            )

        except Exception as exc:
            elapsed = time.monotonic() - start
            logger.exception("discovery scan failed")
            with self._lock:
                self._status = DiscoveryStatus(
                    running=False,
                    last_scan_at=now_iso,
                    scan_duration_secs=round(elapsed, 1),
                    error=str(exc),
                )

        return self.status

    def _process_new_candidates(self, candidates: list[DiscoveryCandidate]) -> None:
        """Emit events and initialize reputation for newly discovered candidates."""
        for c in candidates:
            # Emit event
            try:
                from mentat.api.event_bus import EventType, get_event_bus
                bus = get_event_bus()
                if bus is not None:
                    bus.publish(EventType.LEADER_DISCOVERED, {
                        "address": c.address,
                        "venue": c.venue,
                        "quality_score": c.quality_score,
                        "quality_grade": c.quality_grade,
                        "recommendation": c.recommendation,
                        "handle": c.handle,
                    })
            except Exception:
                pass

            # Initialize reputation
            if c.recommendation in ("strong_copy", "copy"):
                try:
                    from mentat.api.singletons import _get_reputation_engine
                    engine = _get_reputation_engine()
                    engine.update(
                        leader_address=c.address,
                        quality_score=c.quality_score,
                    )
                except Exception:
                    pass

        # Prometheus: count newly discovered leaders
        if candidates:
            try:
                from mentat.api.prometheus import DISCOVERY_NEW_LEADERS
                DISCOVERY_NEW_LEADERS.inc(len(candidates))
            except Exception:
                pass
