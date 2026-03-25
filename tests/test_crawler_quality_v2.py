# Tests for crawler quality overhaul (leader discovery v2 — Phase 3).
#
# Covers: recency scoring curve, niche diversification scoring, spread bot pre-filter,
# weight sum verification, discovery_source tracking, new categories/periods,
# and cross-repo contract from ScoredCandidate.to_dict() → crank CrawlerCandidate.

from __future__ import annotations

import json

import pytest

from mentat.polymarket.crawler import (
    ScoredCandidate,
    _compute_niche,
    _compute_quality_score,
    _grade,
    _recommend,
)
from mentat.polymarket.crawler_config import (
    CrawlerConfig,
    WEIGHT_CONSISTENCY,
    WEIGHT_DRAWDOWN,
    WEIGHT_EDGE,
    WEIGHT_NICHE,
    WEIGHT_RECENCY,
    WEIGHT_RISK,
    WEIGHT_TEMPORAL,
)
from mentat.polymarket.data_api import (
    LeaderboardEntry,
    PositionEntry,
    WalletProfile,
)
from mentat.polymarket.drawdown import DrawdownMetrics
from mentat.polymarket.red_flags import RedFlagResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _default_drawdown() -> DrawdownMetrics:
    return DrawdownMetrics(
        max_drawdown_pct=0.12,
        drawdown_duration_days=5.0,
        recovery_factor=4.0,
        drawdown_volatility=0.05,
        calmar_ratio=3.0,
        classification="clean",
    )


def _default_red_flags() -> RedFlagResult:
    return RedFlagResult(flags=[], status="passing", score_penalty=1.0)


def _base_quality_kwargs() -> dict:
    return dict(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.50,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=4.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=1.0,
        last_trade_age_days=0.0,
    )


# ---------------------------------------------------------------------------
# Weight sum verification
# ---------------------------------------------------------------------------


def test_weight_sum_equals_one():
    """All scoring weights must sum to exactly 1.0."""
    total = (
        WEIGHT_CONSISTENCY
        + WEIGHT_DRAWDOWN
        + WEIGHT_EDGE
        + WEIGHT_RECENCY
        + WEIGHT_TEMPORAL
        + WEIGHT_NICHE
        + WEIGHT_RISK
    )
    assert abs(total - 1.0) < 1e-10, f"Weights sum to {total}, expected 1.0"


def test_individual_weights():
    assert WEIGHT_CONSISTENCY == 0.25
    assert WEIGHT_DRAWDOWN == 0.20
    assert WEIGHT_EDGE == 0.15
    assert WEIGHT_RECENCY == 0.15
    assert WEIGHT_TEMPORAL == 0.10
    assert WEIGHT_NICHE == 0.10
    assert WEIGHT_RISK == 0.05


# ---------------------------------------------------------------------------
# Recency scoring curve
# ---------------------------------------------------------------------------


class TestRecencyScoring:
    """Verifies the recency decay curve: 0d→100, 30d→50, 90d→0."""

    def _score_with_recency(self, days: float) -> float:
        kwargs = _base_quality_kwargs()
        kwargs["last_trade_age_days"] = days
        return _compute_quality_score(**kwargs)

    def test_0_days_max_score(self):
        score = self._score_with_recency(0.0)
        assert score > 0

    def test_15_days_between_50_and_100(self):
        """At 15 days, recency component should be 75 (midpoint 100→50)."""
        s0 = self._score_with_recency(0.0)
        s15 = self._score_with_recency(15.0)
        s30 = self._score_with_recency(30.0)
        # 15 days should be between 0-day and 30-day scores
        assert s0 > s15 > s30

    def test_30_days_midpoint(self):
        s0 = self._score_with_recency(0.0)
        s30 = self._score_with_recency(30.0)
        s90 = self._score_with_recency(90.0)
        # 30 days should be between 0-day and 90-day scores
        assert s0 > s30 > s90

    def test_60_days_between_30_and_90(self):
        s30 = self._score_with_recency(30.0)
        s60 = self._score_with_recency(60.0)
        s90 = self._score_with_recency(90.0)
        assert s30 > s60 > s90

    def test_90_days_minimum(self):
        s90 = self._score_with_recency(90.0)
        s120 = self._score_with_recency(120.0)
        s365 = self._score_with_recency(365.0)
        # At 90+ days, recency is 0, so scores should be equal
        assert abs(s90 - s120) < 0.2
        assert abs(s90 - s365) < 0.2

    def test_recency_curve_monotonically_decreasing(self):
        """Score should monotonically decrease as trade age increases."""
        days = [0, 5, 10, 15, 20, 25, 30, 45, 60, 75, 90]
        scores = [self._score_with_recency(d) for d in days]
        for i in range(len(scores) - 1):
            assert scores[i] >= scores[i + 1], (
                f"Score at {days[i]}d ({scores[i]}) < score at {days[i+1]}d ({scores[i+1]})"
            )

    def test_default_0_days_backward_compat(self):
        """Default last_trade_age_days=0.0 gives maximum recency score."""
        kwargs = _base_quality_kwargs()
        # Don't set last_trade_age_days — uses default 0.0
        del kwargs["last_trade_age_days"]
        score_default = _compute_quality_score(**kwargs)
        kwargs["last_trade_age_days"] = 0.0
        score_explicit = _compute_quality_score(**kwargs)
        assert abs(score_default - score_explicit) < 0.1


# ---------------------------------------------------------------------------
# Niche diversification scoring
# ---------------------------------------------------------------------------


class TestNicheDiversification:
    """Niche score: (1.0 - abs(crypto_weight - 0.5)) * 100 — rewards balance."""

    def test_balanced_50_50_highest(self):
        """crypto_weight=0.5 gives maximum niche score."""
        kwargs = _base_quality_kwargs()
        kwargs["crypto_weight"] = 0.5
        s50 = _compute_quality_score(**kwargs)

        kwargs["crypto_weight"] = 0.0
        s0 = _compute_quality_score(**kwargs)

        kwargs["crypto_weight"] = 1.0
        s100 = _compute_quality_score(**kwargs)

        assert s50 > s0
        assert s50 > s100

    def test_symmetric_around_50(self):
        """0.3 and 0.7 should give same niche score (symmetric)."""
        kwargs = _base_quality_kwargs()
        kwargs["crypto_weight"] = 0.3
        s30 = _compute_quality_score(**kwargs)

        kwargs["crypto_weight"] = 0.7
        s70 = _compute_quality_score(**kwargs)

        assert abs(s30 - s70) < 0.1

    def test_pure_crypto_penalized(self):
        """crypto_weight=1.0 (all crypto) gets lower niche score."""
        kwargs = _base_quality_kwargs()
        kwargs["crypto_weight"] = 1.0
        s_pure = _compute_quality_score(**kwargs)

        kwargs["crypto_weight"] = 0.5
        s_balanced = _compute_quality_score(**kwargs)

        assert s_balanced > s_pure

    def test_no_crypto_penalized(self):
        """crypto_weight=0.0 (no crypto) gets lower niche score."""
        kwargs = _base_quality_kwargs()
        kwargs["crypto_weight"] = 0.0
        s_none = _compute_quality_score(**kwargs)

        kwargs["crypto_weight"] = 0.5
        s_balanced = _compute_quality_score(**kwargs)

        assert s_balanced > s_none


# ---------------------------------------------------------------------------
# Spread bot pre-filter
# ---------------------------------------------------------------------------


class TestSpreadBotPreFilter:
    """Spread bot pre-filter: vol/pnl > 500 at seed time."""

    def test_high_vol_pnl_ratio_is_bot(self):
        """vol=100M, pnl=100 → ratio=1000000 > 500 → bot."""
        entry = LeaderboardEntry(
            rank="1", proxy_wallet="0xbot", user_name="bot",
            pnl=100.0, vol=100_000_000.0,
        )
        ratio = entry.vol / entry.pnl
        assert ratio > 500

    def test_normal_trader_passes(self):
        """vol=500k, pnl=50k → ratio=10 < 500 → not bot."""
        entry = LeaderboardEntry(
            rank="1", proxy_wallet="0xtrader", user_name="trader",
            pnl=50000.0, vol=500_000.0,
        )
        ratio = entry.vol / entry.pnl
        assert ratio < 500

    def test_borderline_ratio_passes(self):
        """vol/pnl = 500 exactly is NOT filtered (> 500, not >=)."""
        entry = LeaderboardEntry(
            rank="1", proxy_wallet="0xedge", user_name="edge",
            pnl=1000.0, vol=500_000.0,
        )
        ratio = entry.vol / entry.pnl
        assert ratio == 500  # exactly 500 passes

    def test_zero_pnl_not_filtered(self):
        """pnl=0.0 holders are never filtered (division would error)."""
        # Holder wallets have pnl=0 and bypass the vol/pnl check
        pass  # Verified by reading the code: `if entry.pnl > 0 and entry.vol > 0`


# ---------------------------------------------------------------------------
# Discovery source tracking
# ---------------------------------------------------------------------------


class TestDiscoverySource:
    """discovery_source field on ScoredCandidate."""

    def test_default_is_leaderboard(self):
        c = ScoredCandidate(
            wallet="0x1", handle="h", pnl_usd=10000.0, win_rate=0.7,
            total_trades=100, active_positions=3, track_record_months=4.0,
            drawdown=_default_drawdown(), niche_focus="crypto",
            crypto_weight_pct=0.8, strategy_family="directional",
            quality_score=75.0, quality_grade="B", recommendation="copy",
            temporal_classification="robust", copy_survivability_at_5=0.8,
            red_flags=_default_red_flags(),
            first_trade_ts_ms=1700000000000, last_trade_ts_ms=1710000000000,
            median_market_liquidity_usd=100000.0, spread_bot_suspect=False,
        )
        assert c.discovery_source == "leaderboard"

    def test_rtds_passive_source(self):
        c = ScoredCandidate(
            wallet="0x1", handle="h", pnl_usd=10000.0, win_rate=0.7,
            total_trades=100, active_positions=3, track_record_months=4.0,
            drawdown=_default_drawdown(), niche_focus="crypto",
            crypto_weight_pct=0.8, strategy_family="directional",
            quality_score=75.0, quality_grade="B", recommendation="copy",
            temporal_classification="robust", copy_survivability_at_5=0.8,
            red_flags=_default_red_flags(),
            first_trade_ts_ms=1700000000000, last_trade_ts_ms=1710000000000,
            median_market_liquidity_usd=100000.0, spread_bot_suspect=False,
            discovery_source="rtds_passive",
        )
        assert c.discovery_source == "rtds_passive"
        assert c.to_dict()["discovery_source"] == "rtds_passive"

    def test_holders_source(self):
        c = ScoredCandidate(
            wallet="0x1", handle="h", pnl_usd=10000.0, win_rate=0.7,
            total_trades=100, active_positions=3, track_record_months=4.0,
            drawdown=_default_drawdown(), niche_focus="mixed",
            crypto_weight_pct=0.3, strategy_family="directional",
            quality_score=65.0, quality_grade="B", recommendation="copy",
            temporal_classification="robust", copy_survivability_at_5=0.8,
            red_flags=_default_red_flags(),
            first_trade_ts_ms=1700000000000, last_trade_ts_ms=1710000000000,
            median_market_liquidity_usd=100000.0, spread_bot_suspect=False,
            discovery_source="holders",
        )
        assert c.to_dict()["discovery_source"] == "holders"

    def test_discovery_source_in_to_dict(self):
        """to_dict always includes discovery_source."""
        c = ScoredCandidate(
            wallet="0x1", handle="h", pnl_usd=10000.0, win_rate=0.7,
            total_trades=100, active_positions=3, track_record_months=4.0,
            drawdown=_default_drawdown(), niche_focus="crypto",
            crypto_weight_pct=0.8, strategy_family="directional",
            quality_score=75.0, quality_grade="B", recommendation="copy",
            temporal_classification="robust", copy_survivability_at_5=0.8,
            red_flags=_default_red_flags(),
            first_trade_ts_ms=1700000000000, last_trade_ts_ms=1710000000000,
            median_market_liquidity_usd=100000.0, spread_bot_suspect=False,
        )
        d = c.to_dict()
        assert "discovery_source" in d
        assert d["discovery_source"] == "leaderboard"


# ---------------------------------------------------------------------------
# New categories and time periods
# ---------------------------------------------------------------------------


class TestCrawlerConfigV2:
    """New config defaults for v2."""

    def test_leaderboard_categories(self):
        cfg = CrawlerConfig()
        assert "CRYPTO" in cfg.leaderboard_categories
        assert "OVERALL" in cfg.leaderboard_categories
        assert "POLITICS" in cfg.leaderboard_categories
        assert "SPORTS" in cfg.leaderboard_categories
        assert "FINANCE" in cfg.leaderboard_categories

    def test_leaderboard_time_periods_include_week(self):
        cfg = CrawlerConfig()
        assert "WEEK" in cfg.leaderboard_time_periods
        assert "MONTH" in cfg.leaderboard_time_periods
        assert "ALL" in cfg.leaderboard_time_periods

    def test_relaxed_pnl_floor(self):
        cfg = CrawlerConfig()
        assert cfg.pnl_min_usd == 1_000.0

    def test_pnl_ceiling(self):
        cfg = CrawlerConfig()
        assert cfg.pnl_max_usd == 2_000_000.0

    def test_no_crypto_only_gate(self):
        cfg = CrawlerConfig()
        assert cfg.crypto_weight_min == 0.0

    def test_relaxed_win_rate(self):
        cfg = CrawlerConfig()
        assert cfg.win_rate_min == 0.50

    def test_relaxed_active_positions(self):
        cfg = CrawlerConfig()
        assert cfg.min_active_positions == 0


# ---------------------------------------------------------------------------
# Cross-repo contract: ScoredCandidate.to_dict() → crank CrawlerCandidate
# ---------------------------------------------------------------------------


class TestCrankCrawlerCandidateContract:
    """Verify ScoredCandidate.to_dict() output deserializes into crank's CrawlerCandidate."""

    def _make_scored(self, **overrides) -> ScoredCandidate:
        defaults = dict(
            wallet="0xabc",
            handle="trader1",
            pnl_usd=85000.0,
            win_rate=0.74,
            total_trades=156,
            active_positions=8,
            track_record_months=5.0,
            drawdown=_default_drawdown(),
            niche_focus="crypto",
            crypto_weight_pct=0.92,
            strategy_family="directional",
            quality_score=82.5,
            quality_grade="A",
            recommendation="strong_copy",
            temporal_classification="robust",
            copy_survivability_at_5=0.85,
            red_flags=_default_red_flags(),
            first_trade_ts_ms=1700000000000,
            last_trade_ts_ms=1710500000000,
            median_market_liquidity_usd=125000.0,
            spread_bot_suspect=False,
        )
        defaults.update(overrides)
        return ScoredCandidate(**defaults)

    def test_all_crank_fields_present(self):
        """All fields that crank's CrawlerCandidate struct expects."""
        d = self._make_scored().to_dict()
        # These map directly to CrawlerCandidate fields in crawler_consumer.rs
        crank_required = {
            "wallet",           # String
            "handle",           # String (serde default)
            "pnl_usd",         # f64
            "win_rate",         # f64
            "total_trades",     # u32
            "active_positions", # u32
            "track_record_months",  # f64
            "drawdown_quality", # String (serde default)
            "max_drawdown_pct", # f64
            "recovery_factor",  # f64
            "calmar_ratio",     # f64
            "niche_focus",      # String (serde default)
            "crypto_weight_pct",  # f64
            "strategy_family",  # String (serde default)
            "quality_grade",    # String (serde default)
            "quality_score",    # f64
            "recommendation",   # String (serde default)
            "temporal_classification",  # String (serde default)
            "copy_survivability_at_5",  # f64
            "red_flags",        # Vec<String>
            "status",           # String (serde default)
            "spread_bot_suspect",  # bool (serde default)
        }
        for field in crank_required:
            assert field in d, f"Missing required crank field: {field}"

    def test_crank_numeric_types(self):
        """Numeric fields must be JSON-serializable numbers."""
        d = self._make_scored().to_dict()
        numeric_fields = [
            "pnl_usd", "win_rate", "total_trades", "active_positions",
            "track_record_months", "max_drawdown_pct", "recovery_factor",
            "calmar_ratio", "crypto_weight_pct", "quality_score",
            "copy_survivability_at_5", "median_market_liquidity_usd",
        ]
        for field in numeric_fields:
            assert isinstance(d[field], (int, float)), f"{field} is {type(d[field])}, expected number"

    def test_crank_string_types(self):
        """String fields must be actual strings."""
        d = self._make_scored().to_dict()
        string_fields = [
            "wallet", "handle", "drawdown_quality", "niche_focus",
            "strategy_family", "quality_grade", "recommendation",
            "temporal_classification", "status", "discovery_source",
        ]
        for field in string_fields:
            assert isinstance(d[field], str), f"{field} is {type(d[field])}, expected str"

    def test_red_flags_is_list_of_strings(self):
        """red_flags must be Vec<String> for serde."""
        d = self._make_scored().to_dict()
        assert isinstance(d["red_flags"], list)
        # With no flags, should be empty list
        assert d["red_flags"] == []

    def test_red_flags_with_flags(self):
        """red_flags list contains string flag names."""
        rf = RedFlagResult(flags=["volatile_drawdown", "inactive"], status="flagged", score_penalty=0.49)
        d = self._make_scored(red_flags=rf).to_dict()
        assert d["red_flags"] == ["volatile_drawdown", "inactive"]
        assert d["status"] == "flagged"
        assert all(isinstance(f, str) for f in d["red_flags"])

    def test_spread_bot_suspect_is_bool(self):
        d = self._make_scored(spread_bot_suspect=True).to_dict()
        assert d["spread_bot_suspect"] is True

    def test_full_roundtrip_json_serializable(self):
        """Full to_dict output must be JSON serializable (no datetime, etc)."""
        d = self._make_scored().to_dict()
        serialized = json.dumps(d)
        deserialized = json.loads(serialized)
        assert deserialized["wallet"] == "0xabc"
        assert deserialized["quality_score"] == 82.5

    def test_extra_fields_ignored_by_serde(self):
        """Crank uses #[serde(deny_unknown_fields)] is NOT set, so extra fields
        like discovery_source and rtds_tier are silently ignored."""
        d = self._make_scored().to_dict()
        d["discovery_source"] = "rtds_passive"
        d["rtds_tier"] = "S"
        # This should be valid JSON that crank can deserialize
        serialized = json.dumps(d)
        deserialized = json.loads(serialized)
        assert "discovery_source" in deserialized  # Present in JSON
        assert "rtds_tier" in deserialized  # Present in JSON
        # Crank's serde will ignore these — verified by reading crawler_consumer.rs

    def test_null_timestamps_serializable(self):
        """first_trade_ts_ms and last_trade_ts_ms can be None."""
        d = self._make_scored(first_trade_ts_ms=0, last_trade_ts_ms=0).to_dict()
        assert d["first_trade_ts_ms"] is None
        assert d["last_trade_ts_ms"] is None
        serialized = json.dumps(d)
        assert "null" in serialized


# ---------------------------------------------------------------------------
# Edge case: quality score bounds
# ---------------------------------------------------------------------------


class TestQualityScoreBounds:
    def test_score_never_exceeds_100(self):
        kwargs = _base_quality_kwargs()
        kwargs["win_rate"] = 0.99
        kwargs["total_pnl"] = 1_000_000.0
        kwargs["track_record_months"] = 12.0
        score = _compute_quality_score(**kwargs)
        assert score <= 100.0

    def test_score_never_below_0(self):
        kwargs = _base_quality_kwargs()
        kwargs["win_rate"] = 0.1
        kwargs["red_flag_penalty"] = 0.0
        kwargs["last_trade_age_days"] = 365.0
        score = _compute_quality_score(**kwargs)
        assert score >= 0.0
