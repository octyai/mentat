# RTDS candidate scorer: scores discovery candidates from crank's RTDS passive accumulator.
#
# Two ingestion modes:
#   1. Immediate: tier S/A candidates arrive via pub/sub (crank:discovery:new_candidate)
#   2. Batch: tier B/C candidates polled from crank:discovery:candidates key every 4h
#
# Both paths run the same scoring pipeline (profile fetch → drawdown → red flags → quality).
# Passing candidates are merged into crank:crawler:candidates (existing contract).

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# Dedup window: don't re-score the same address within this period.
DEFAULT_DEDUP_TTL_SECS = 4 * 3600  # 4 hours
# Maximum batch size per poll cycle (avoid hammering Data API).
DEFAULT_BATCH_LIMIT = 50


@dataclass
class ScorerStats:
    """Observability counters for the RTDS scorer."""
    immediate_received: int = 0
    immediate_scored: int = 0
    immediate_passed: int = 0
    batch_polled: int = 0
    batch_scored: int = 0
    batch_passed: int = 0
    dedup_skipped: int = 0
    errors: int = 0
    last_run_at: str | None = None


class RtdsCandidateScorer:
    """Scores RTDS discovery candidates through the existing crawler pipeline.

    Thread-safe: all mutable state is protected by a lock.
    """

    def __init__(
        self,
        dedup_ttl_secs: int = DEFAULT_DEDUP_TTL_SECS,
        batch_limit: int = DEFAULT_BATCH_LIMIT,
    ) -> None:
        self._lock = threading.Lock()
        self._scored_recently: dict[str, float] = {}  # address → timestamp
        self._dedup_ttl = dedup_ttl_secs
        self._batch_limit = batch_limit
        self._stats = ScorerStats()

    @property
    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "immediate_received": self._stats.immediate_received,
                "immediate_scored": self._stats.immediate_scored,
                "immediate_passed": self._stats.immediate_passed,
                "batch_polled": self._stats.batch_polled,
                "batch_scored": self._stats.batch_scored,
                "batch_passed": self._stats.batch_passed,
                "dedup_skipped": self._stats.dedup_skipped,
                "errors": self._stats.errors,
                "last_run_at": self._stats.last_run_at,
                "dedup_cache_size": len(self._scored_recently),
            }

    # ------------------------------------------------------------------
    # Immediate scoring (tier S/A via pub/sub)
    # ------------------------------------------------------------------

    def score_immediate(self, candidate: dict[str, Any]) -> None:
        """Score a single RTDS candidate received via pub/sub.

        Called from the DragonflySubscriber handler thread.
        Only processes tier S and A for immediate scoring.
        """
        proxy_wallet = candidate.get("proxy_wallet", "")
        tier = candidate.get("tier", "")

        with self._lock:
            self._stats.immediate_received += 1

        if tier not in ("S", "A"):
            return

        if not proxy_wallet:
            logger.warning("[rtds-scorer] immediate candidate missing proxy_wallet")
            return

        if self._is_recently_scored(proxy_wallet):
            with self._lock:
                self._stats.dedup_skipped += 1
            return

        scored = self._score_wallet(proxy_wallet, source="rtds_passive", rtds_tier=tier)
        with self._lock:
            self._stats.immediate_scored += 1
            if scored:
                self._stats.immediate_passed += 1

    # ------------------------------------------------------------------
    # Batch scoring (tier B/C via key poll)
    # ------------------------------------------------------------------

    def run_batch_poll(self) -> None:
        """Poll crank:discovery:candidates and score tier B/C candidates.

        Called by the scheduler job every 4h.
        """
        from datetime import datetime, timezone

        now_iso = datetime.now(timezone.utc).isoformat()

        candidates = self._fetch_discovery_candidates()
        if not candidates:
            logger.debug("[rtds-scorer] batch poll: no candidates found")
            return

        with self._lock:
            self._stats.batch_polled += len(candidates)
            self._stats.last_run_at = now_iso

        # Filter to B/C tier and dedup
        to_score: list[dict[str, Any]] = []
        for c in candidates:
            wallet = c.get("proxy_wallet", "")
            tier = c.get("tier", "")
            if not wallet:
                continue
            # S/A are handled by immediate path; batch handles B/C (and any S/A missed)
            if self._is_recently_scored(wallet):
                with self._lock:
                    self._stats.dedup_skipped += 1
                continue
            to_score.append(c)

        to_score = to_score[: self._batch_limit]

        if not to_score:
            logger.info("[rtds-scorer] batch poll: all %d candidates already scored recently", len(candidates))
            return

        logger.info("[rtds-scorer] batch poll: scoring %d/%d candidates", len(to_score), len(candidates))

        passed = 0
        for c in to_score:
            wallet = c.get("proxy_wallet", "")
            tier = c.get("tier", "C")
            result = self._score_wallet(wallet, source="rtds_passive", rtds_tier=tier)
            with self._lock:
                self._stats.batch_scored += 1
                if result:
                    self._stats.batch_passed += 1
                    passed += 1

        logger.info("[rtds-scorer] batch poll complete: %d scored, %d passed", len(to_score), passed)

    # ------------------------------------------------------------------
    # Core scoring
    # ------------------------------------------------------------------

    def _score_wallet(self, wallet: str, source: str, rtds_tier: str) -> bool:
        """Fetch profile, run scoring pipeline, publish if passing. Returns True if published."""
        try:
            from mentat.polymarket.crawler import _evaluate_candidate
            from mentat.polymarket.crawler_config import CrawlerConfig
            from mentat.polymarket.data_api import PolymarketDataApi

            cfg = CrawlerConfig.from_env()
            # Use relaxed PnL floor for RTDS discovery candidates
            cfg.pnl_min_usd = float(os.environ.get("MENTAT_RTDS_PNL_MIN", "1000"))

            api = PolymarketDataApi(
                data_api_url=cfg.data_api_base_url,
                clob_api_url=cfg.clob_api_base_url,
                gamma_api_url=cfg.gamma_api_base_url,
                rate_limit_rps=cfg.rate_limit_rps,
                timeout=cfg.timeout_secs,
            )

            now_secs = int(time.time())
            scored = _evaluate_candidate(api, cfg, wallet, "", now_secs)

            # Mark as scored regardless of result
            self._mark_scored(wallet)

            if scored is None:
                logger.debug("[rtds-scorer] %s: gated out by hard filters", wallet[:12])
                return False

            # Publish to crawler candidates key (existing contract)
            candidate_dict = scored.to_dict()
            candidate_dict["discovery_source"] = source
            candidate_dict["rtds_tier"] = rtds_tier

            self._publish_to_crawler(candidate_dict)

            logger.info(
                "[rtds-scorer] %s: score=%.1f grade=%s rec=%s tier=%s",
                wallet[:12], scored.quality_score, scored.quality_grade,
                scored.recommendation, rtds_tier,
            )
            return True

        except Exception as exc:
            logger.warning("[rtds-scorer] failed to score %s: %s", wallet[:12], exc)
            with self._lock:
                self._stats.errors += 1
            # Still mark as scored to avoid retry-hammering on persistent errors
            self._mark_scored(wallet)
            return False

    # Lua script for atomic merge into crawler candidates key.
    # Avoids race condition between RTDS scorer (merge) and leaderboard crawler (wholesale SET).
    # The script runs atomically on the Redis/Dragonfly server.
    _MERGE_LUA = """
    local key = KEYS[1]
    local new_candidate = ARGV[1]
    local wallet = ARGV[2]
    local ttl = tonumber(ARGV[3])

    local raw = redis.call('GET', key)
    local existing = {}
    if raw then
        existing = cjson.decode(raw)
    end

    -- Remove existing entry with same wallet
    local updated = {}
    for _, c in ipairs(existing) do
        if c['wallet'] ~= wallet then
            updated[#updated + 1] = c
        end
    end

    -- Append new candidate
    updated[#updated + 1] = cjson.decode(new_candidate)

    -- Sort by quality_score descending
    table.sort(updated, function(a, b)
        return (a['quality_score'] or 0) > (b['quality_score'] or 0)
    end)

    redis.call('SET', key, cjson.encode(updated), 'EX', ttl)
    return #updated
    """

    def _publish_to_crawler(self, candidate: dict[str, Any]) -> None:
        """Atomically merge scored candidate into the existing crank:crawler:candidates key.

        Uses a Lua script to perform GET-modify-SET atomically on the server,
        preventing race conditions with the leaderboard crawler's wholesale SET.
        """
        try:
            import redis as redis_lib

            url = os.environ.get("DRAGONFLY_URL")
            if not url:
                logger.debug("[rtds-scorer] DRAGONFLY_URL not set; skipping publish")
                return

            client = redis_lib.Redis.from_url(
                url, decode_responses=True,
                socket_connect_timeout=5, socket_timeout=5,
            )

            key = "crank:crawler:candidates"
            ttl = 7200
            wallet = candidate.get("wallet", "")

            candidate_json = json.dumps(candidate, default=str)
            count = client.eval(self._MERGE_LUA, 1, key, candidate_json, wallet, ttl)

            client.publish("crank:crawler:updated", "")
            client.close()

            logger.debug("[rtds-scorer] published %s to %s (%s total)", wallet[:12], key, count)

        except Exception as exc:
            logger.warning("[rtds-scorer] publish failed: %s", exc)

    # ------------------------------------------------------------------
    # Dragonfly helpers
    # ------------------------------------------------------------------

    def _fetch_discovery_candidates(self) -> list[dict[str, Any]]:
        """Read crank:discovery:candidates from Dragonfly."""
        try:
            import redis as redis_lib

            url = os.environ.get("DRAGONFLY_URL")
            if not url:
                return []

            client = redis_lib.Redis.from_url(
                url, decode_responses=True,
                socket_connect_timeout=5, socket_timeout=5,
            )

            from mentat.api.dragonfly import KEY_DISCOVERY_CANDIDATES
            raw = client.get(KEY_DISCOVERY_CANDIDATES)
            client.close()

            if not raw:
                return []

            data = json.loads(raw)
            if isinstance(data, list):
                return data
            return []

        except Exception as exc:
            logger.warning("[rtds-scorer] failed to fetch discovery candidates: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Dedup
    # ------------------------------------------------------------------

    def _is_recently_scored(self, wallet: str) -> bool:
        """Check if wallet was scored within the dedup window."""
        now = time.time()
        with self._lock:
            # Opportunistic cleanup of expired entries
            if len(self._scored_recently) > 5000:
                self._scored_recently = {
                    k: v for k, v in self._scored_recently.items()
                    if now - v < self._dedup_ttl
                }
            ts = self._scored_recently.get(wallet)
            if ts is not None and now - ts < self._dedup_ttl:
                return True
            return False

    def _mark_scored(self, wallet: str) -> None:
        with self._lock:
            self._scored_recently[wallet] = time.time()


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_scorer: RtdsCandidateScorer | None = None
_scorer_lock = threading.Lock()


def get_rtds_scorer() -> RtdsCandidateScorer:
    """Get or create the global RTDS candidate scorer."""
    global _scorer
    with _scorer_lock:
        if _scorer is None:
            dedup_ttl = int(os.environ.get("MENTAT_RTDS_DEDUP_TTL_SECS", str(DEFAULT_DEDUP_TTL_SECS)))
            batch_limit = int(os.environ.get("MENTAT_RTDS_BATCH_LIMIT", str(DEFAULT_BATCH_LIMIT)))
            _scorer = RtdsCandidateScorer(
                dedup_ttl_secs=dedup_ttl,
                batch_limit=batch_limit,
            )
        return _scorer


def reset_rtds_scorer() -> None:
    """Reset singleton (for tests)."""
    global _scorer
    with _scorer_lock:
        _scorer = None
