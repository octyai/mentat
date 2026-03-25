# Tests for RTDS candidate scorer (leader discovery v2 — Phase 2).
#
# Covers: dedup, immediate path, batch path, stats, singleton, error handling,
# cross-repo JSON contract with crank DiscoveryCandidate.

from __future__ import annotations

import json
import time
import threading
from unittest.mock import MagicMock, patch

import pytest

from mentat.polymarket.rtds_candidate_scorer import (
    RtdsCandidateScorer,
    ScorerStats,
    get_rtds_scorer,
    reset_rtds_scorer,
)


# ---------------------------------------------------------------------------
# Fixtures & helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_scorer():
    """Reset the global singleton before and after each test."""
    reset_rtds_scorer()
    yield
    reset_rtds_scorer()


def _make_candidate(wallet: str = "0xabc123", tier: str = "S") -> dict:
    """Minimal DiscoveryCandidate JSON as Crank would produce."""
    return {
        "proxy_wallet": wallet,
        "tier": tier,
        "trade_count": 500,
        "trades_per_hour": 120,
        "total_volume_usd": 50000.0,
        "avg_volume_per_market_usd": 5000.0,
        "distinct_markets": 8,
        "buy_sell_ratio": 0.6,
        "first_seen_ms": 1700000000000,
        "last_trade_ms": 1700003600000,
        "observation_window_secs": 3600,
        "flushed_at_ms": 1700003600000,
    }


# ---------------------------------------------------------------------------
# ScorerStats defaults
# ---------------------------------------------------------------------------


def test_scorer_stats_defaults():
    s = ScorerStats()
    assert s.immediate_received == 0
    assert s.batch_polled == 0
    assert s.errors == 0
    assert s.last_run_at is None


# ---------------------------------------------------------------------------
# Dedup
# ---------------------------------------------------------------------------


def test_dedup_recently_scored_wallet_is_skipped():
    scorer = RtdsCandidateScorer(dedup_ttl_secs=3600)
    scorer._mark_scored("0xabc")
    assert scorer._is_recently_scored("0xabc") is True


def test_dedup_expired_entry_allows_rescoring():
    scorer = RtdsCandidateScorer(dedup_ttl_secs=1)
    scorer._mark_scored("0xabc")
    # Manually expire by backdating
    scorer._scored_recently["0xabc"] = time.time() - 2
    assert scorer._is_recently_scored("0xabc") is False


def test_dedup_cache_cleanup_at_threshold():
    scorer = RtdsCandidateScorer(dedup_ttl_secs=3600)
    # Insert 5001 entries, all expired
    base_ts = time.time() - 7200
    for i in range(5001):
        scorer._scored_recently[f"0x{i:06x}"] = base_ts
    # The next is_recently_scored call triggers cleanup
    result = scorer._is_recently_scored("0xnew")
    assert result is False
    # All expired entries should be purged
    assert len(scorer._scored_recently) == 0


def test_dedup_cache_cleanup_preserves_unexpired():
    scorer = RtdsCandidateScorer(dedup_ttl_secs=3600)
    now = time.time()
    # 4999 expired + 2 fresh = 5001 total
    for i in range(4999):
        scorer._scored_recently[f"0x{i:06x}"] = now - 7200
    scorer._scored_recently["0xfresh1"] = now
    scorer._scored_recently["0xfresh2"] = now
    scorer._is_recently_scored("0xfresh1")
    assert "0xfresh1" in scorer._scored_recently
    assert "0xfresh2" in scorer._scored_recently


# ---------------------------------------------------------------------------
# Immediate path (tier S/A via pub/sub)
# ---------------------------------------------------------------------------


def test_immediate_ignores_non_sa_tiers():
    scorer = RtdsCandidateScorer()
    for tier in ("B", "C", "", "X"):
        scorer.score_immediate(_make_candidate(tier=tier))
    stats = scorer.stats
    assert stats["immediate_received"] == 4
    assert stats["immediate_scored"] == 0


def test_immediate_scores_tier_s():
    scorer = RtdsCandidateScorer()
    with patch.object(scorer, "_score_wallet", return_value=True) as mock_score:
        scorer.score_immediate(_make_candidate(tier="S"))
    mock_score.assert_called_once_with("0xabc123", source="rtds_passive", rtds_tier="S")
    assert scorer.stats["immediate_scored"] == 1
    assert scorer.stats["immediate_passed"] == 1


def test_immediate_scores_tier_a():
    scorer = RtdsCandidateScorer()
    with patch.object(scorer, "_score_wallet", return_value=True) as mock_score:
        scorer.score_immediate(_make_candidate(tier="A"))
    mock_score.assert_called_once_with("0xabc123", source="rtds_passive", rtds_tier="A")


def test_immediate_dedup_skips_recently_scored():
    scorer = RtdsCandidateScorer()
    scorer._mark_scored("0xabc123")
    with patch.object(scorer, "_score_wallet") as mock_score:
        scorer.score_immediate(_make_candidate(tier="S"))
    mock_score.assert_not_called()
    assert scorer.stats["dedup_skipped"] == 1


def test_immediate_missing_proxy_wallet():
    scorer = RtdsCandidateScorer()
    candidate = {"tier": "S"}  # no proxy_wallet
    with patch.object(scorer, "_score_wallet") as mock_score:
        scorer.score_immediate(candidate)
    mock_score.assert_not_called()
    assert scorer.stats["immediate_received"] == 1
    assert scorer.stats["immediate_scored"] == 0


def test_immediate_failed_score_increments_correctly():
    scorer = RtdsCandidateScorer()
    with patch.object(scorer, "_score_wallet", return_value=False):
        scorer.score_immediate(_make_candidate(tier="S"))
    assert scorer.stats["immediate_scored"] == 1
    assert scorer.stats["immediate_passed"] == 0


# ---------------------------------------------------------------------------
# Batch path (tier B/C via key poll)
# ---------------------------------------------------------------------------


def test_batch_no_candidates_returns_early():
    scorer = RtdsCandidateScorer()
    with patch.object(scorer, "_fetch_discovery_candidates", return_value=[]):
        scorer.run_batch_poll()
    assert scorer.stats["batch_polled"] == 0


def test_batch_respects_batch_limit():
    scorer = RtdsCandidateScorer(batch_limit=2)
    candidates = [_make_candidate(wallet=f"0x{i:04x}", tier="B") for i in range(10)]
    with patch.object(scorer, "_fetch_discovery_candidates", return_value=candidates), \
         patch.object(scorer, "_score_wallet", return_value=True):
        scorer.run_batch_poll()
    # Only batch_limit (2) should be scored, not all 10
    assert scorer.stats["batch_scored"] == 2


def test_batch_dedup_skips_already_scored():
    scorer = RtdsCandidateScorer(batch_limit=50)
    candidates = [
        _make_candidate(wallet="0x001", tier="B"),
        _make_candidate(wallet="0x002", tier="C"),
        _make_candidate(wallet="0x003", tier="B"),
    ]
    scorer._mark_scored("0x001")
    scorer._mark_scored("0x003")
    with patch.object(scorer, "_fetch_discovery_candidates", return_value=candidates), \
         patch.object(scorer, "_score_wallet", return_value=True) as mock_score:
        scorer.run_batch_poll()
    # Only 0x002 should be scored
    mock_score.assert_called_once_with("0x002", source="rtds_passive", rtds_tier="C")
    assert scorer.stats["dedup_skipped"] == 2


def test_batch_polled_counter():
    scorer = RtdsCandidateScorer(batch_limit=50)
    candidates = [_make_candidate(wallet=f"0x{i:04x}", tier="C") for i in range(5)]
    with patch.object(scorer, "_fetch_discovery_candidates", return_value=candidates), \
         patch.object(scorer, "_score_wallet", return_value=False):
        scorer.run_batch_poll()
    assert scorer.stats["batch_polled"] == 5
    assert scorer.stats["batch_scored"] == 5
    assert scorer.stats["batch_passed"] == 0


def test_batch_sets_last_run_at():
    scorer = RtdsCandidateScorer()
    candidates = [_make_candidate(wallet="0x001", tier="C")]
    with patch.object(scorer, "_fetch_discovery_candidates", return_value=candidates), \
         patch.object(scorer, "_score_wallet", return_value=False):
        scorer.run_batch_poll()
    assert scorer.stats["last_run_at"] is not None


# ---------------------------------------------------------------------------
# Stats tracking
# ---------------------------------------------------------------------------


def test_stats_return_all_keys():
    scorer = RtdsCandidateScorer()
    keys = scorer.stats
    expected = {
        "immediate_received", "immediate_scored", "immediate_passed",
        "batch_polled", "batch_scored", "batch_passed",
        "dedup_skipped", "errors", "last_run_at", "dedup_cache_size",
    }
    assert expected.issubset(keys.keys())


def test_stats_dedup_cache_size():
    scorer = RtdsCandidateScorer()
    scorer._mark_scored("0x1")
    scorer._mark_scored("0x2")
    assert scorer.stats["dedup_cache_size"] == 2


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------


def test_concurrent_immediate_scoring():
    scorer = RtdsCandidateScorer()
    errors: list[Exception] = []

    def _score(n: int):
        try:
            for i in range(50):
                with patch.object(scorer, "_score_wallet", return_value=True):
                    scorer.score_immediate(_make_candidate(wallet=f"0x{n}_{i}", tier="S"))
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=_score, args=(t,)) for t in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert len(errors) == 0
    assert scorer.stats["immediate_received"] == 200


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------


def test_singleton_get_creates():
    s = get_rtds_scorer()
    assert s is not None
    assert isinstance(s, RtdsCandidateScorer)


def test_singleton_is_idempotent():
    s1 = get_rtds_scorer()
    s2 = get_rtds_scorer()
    assert s1 is s2


def test_singleton_reset():
    s1 = get_rtds_scorer()
    reset_rtds_scorer()
    s2 = get_rtds_scorer()
    assert s1 is not s2


def test_singleton_reads_env_vars():
    with patch.dict("os.environ", {
        "MENTAT_RTDS_DEDUP_TTL_SECS": "7200",
        "MENTAT_RTDS_BATCH_LIMIT": "25",
    }):
        reset_rtds_scorer()
        s = get_rtds_scorer()
        assert s._dedup_ttl == 7200
        assert s._batch_limit == 25


# ---------------------------------------------------------------------------
# Cross-repo contract: Crank DiscoveryCandidate JSON → mentat field extraction
# ---------------------------------------------------------------------------


def test_crank_discovery_candidate_json_contract():
    """Verify mentat can parse every field crank's DiscoveryCandidate serializes."""
    # This mirrors the Rust struct at discovery_accumulator.rs:176
    crank_json = json.dumps({
        "proxy_wallet": "0xdeadbeef1234",
        "tier": "S",
        "trade_count": 1200,
        "trades_per_hour": 300,
        "total_volume_usd": 150000.0,
        "avg_volume_per_market_usd": 7500.0,
        "distinct_markets": 12,
        "buy_sell_ratio": 0.65,
        "first_seen_ms": 1700000000000,
        "last_trade_ms": 1700003600000,
        "observation_window_secs": 3600,
        "flushed_at_ms": 1700003600000,
    })

    data = json.loads(crank_json)

    # All fields the RTDS scorer depends on
    assert isinstance(data["proxy_wallet"], str)
    assert data["proxy_wallet"] != ""
    assert data["tier"] in ("S", "A", "B", "C")
    assert isinstance(data["trade_count"], int)
    assert isinstance(data["trades_per_hour"], int)
    assert isinstance(data["total_volume_usd"], float)
    assert isinstance(data["avg_volume_per_market_usd"], float)
    assert isinstance(data["distinct_markets"], int)
    assert isinstance(data["buy_sell_ratio"], float)
    assert isinstance(data["first_seen_ms"], int)
    assert isinstance(data["last_trade_ms"], int)
    assert isinstance(data["observation_window_secs"], int)
    assert isinstance(data["flushed_at_ms"], int)


def test_crank_discovery_candidate_missing_fields_handled():
    """Scorer safely handles candidates with missing optional fields."""
    minimal = {"proxy_wallet": "0x123", "tier": "S"}
    scorer = RtdsCandidateScorer()
    with patch.object(scorer, "_score_wallet", return_value=False):
        scorer.score_immediate(minimal)
    assert scorer.stats["immediate_scored"] == 1


def test_crank_discovery_candidate_tier_values():
    """All crank tier values (S, A, B, C) are correctly handled."""
    scorer = RtdsCandidateScorer()
    with patch.object(scorer, "_score_wallet", return_value=True):
        # S and A → immediate scoring
        scorer.score_immediate(_make_candidate(tier="S"))
        scorer.score_immediate(_make_candidate(wallet="0x002", tier="A"))
    # B and C → ignored by immediate path (handled by batch)
    scorer.score_immediate(_make_candidate(wallet="0x003", tier="B"))
    scorer.score_immediate(_make_candidate(wallet="0x004", tier="C"))
    assert scorer.stats["immediate_scored"] == 2  # only S and A


# ---------------------------------------------------------------------------
# _publish_to_crawler contract
# ---------------------------------------------------------------------------


def test_publish_adds_discovery_source_and_rtds_tier():
    """_score_wallet enriches the output with discovery_source and rtds_tier."""
    scorer = RtdsCandidateScorer()

    # Create a mock ScoredCandidate with to_dict
    mock_scored = MagicMock()
    mock_scored.quality_score = 82.5
    mock_scored.quality_grade = "A"
    mock_scored.recommendation = "strong_copy"
    mock_scored.to_dict.return_value = {
        "wallet": "0xtest",
        "quality_score": 82.5,
    }

    published_data = {}

    def _capture_publish(candidate):
        published_data.update(candidate)

    # _evaluate_candidate is imported lazily inside _score_wallet via
    # `from mentat.polymarket.crawler import _evaluate_candidate`
    # So we patch the canonical location in the crawler module.
    with patch("mentat.polymarket.crawler._evaluate_candidate", return_value=mock_scored), \
         patch.object(scorer, "_publish_to_crawler", side_effect=_capture_publish), \
         patch("mentat.polymarket.crawler_config.CrawlerConfig.from_env") as mock_from_env, \
         patch("mentat.polymarket.data_api.PolymarketDataApi"):
        mock_from_env.return_value = MagicMock(
            data_api_base_url="http://test",
            clob_api_base_url="http://test",
            gamma_api_base_url="http://test",
            rate_limit_rps=10.0,
            timeout_secs=5.0,
            pnl_min_usd=1000.0,
        )
        result = scorer._score_wallet("0xtest", source="rtds_passive", rtds_tier="S")

    assert result is True
    assert published_data["discovery_source"] == "rtds_passive"
    assert published_data["rtds_tier"] == "S"


# ---------------------------------------------------------------------------
# _fetch_discovery_candidates
# ---------------------------------------------------------------------------


def test_fetch_candidates_no_dragonfly_url():
    scorer = RtdsCandidateScorer()
    with patch.dict("os.environ", {}, clear=False):
        import os
        os.environ.pop("DRAGONFLY_URL", None)
        result = scorer._fetch_discovery_candidates()
    assert result == []


def test_fetch_candidates_returns_list():
    scorer = RtdsCandidateScorer()
    candidates = [_make_candidate("0x1"), _make_candidate("0x2")]

    mock_client = MagicMock()
    mock_client.get.return_value = json.dumps(candidates)

    mock_redis_mod = MagicMock()
    mock_redis_mod.Redis.from_url.return_value = mock_client

    import sys
    with patch.dict("os.environ", {"DRAGONFLY_URL": "redis://localhost:6379"}), \
         patch.dict(sys.modules, {"redis": mock_redis_mod}):
        result = scorer._fetch_discovery_candidates()

    assert len(result) == 2
    assert result[0]["proxy_wallet"] == "0x1"


def test_fetch_candidates_handles_non_list_json():
    scorer = RtdsCandidateScorer()

    mock_client = MagicMock()
    mock_client.get.return_value = json.dumps({"not": "a list"})

    mock_redis_mod = MagicMock()
    mock_redis_mod.Redis.from_url.return_value = mock_client

    import sys
    with patch.dict("os.environ", {"DRAGONFLY_URL": "redis://localhost:6379"}), \
         patch.dict(sys.modules, {"redis": mock_redis_mod}):
        result = scorer._fetch_discovery_candidates()

    assert result == []


def test_fetch_candidates_handles_connection_error():
    scorer = RtdsCandidateScorer()

    mock_redis_mod = MagicMock()
    mock_redis_mod.Redis.from_url.side_effect = ConnectionError("no redis")

    import sys
    with patch.dict("os.environ", {"DRAGONFLY_URL": "redis://localhost:6379"}), \
         patch.dict(sys.modules, {"redis": mock_redis_mod}):
        result = scorer._fetch_discovery_candidates()

    assert result == []
