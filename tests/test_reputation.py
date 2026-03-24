# Tests for leader reputation model and database.

from __future__ import annotations

import threading
from typing import Any

import pytest

from mentat.polymarket.reputation import (
    LeaderReputation,
    ReputationConfig,
    ReputationEngine,
    _classify_trend,
    _score_to_grade,
)
from mentat.polymarket.reputation_db import ReputationDB


# ---------------------------------------------------------------------------
# Stateful mock backend for ReputationDB tests
# ---------------------------------------------------------------------------


class _RepMockBackend:
    """In-memory mock DatabaseBackend for ReputationDB tests."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        # mentat.leader_reputation keyed by leader_address
        self._reputation: dict[str, dict[str, Any]] = {}
        # timeseries.reputation_history list
        self._history: list[dict[str, Any]] = []

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # leader_reputation upsert
            if "leader_reputation" in s and s.startswith("insert"):
                (leader_address, reputation_score, quality_score, reputation_grade,
                 trend, trend_slope, decay_rate, regime_at_update,
                 n_observations, last_updated) = params
                self._reputation[leader_address] = {
                    "leader_address": leader_address,
                    "reputation_score": reputation_score,
                    "quality_score": quality_score,
                    "reputation_grade": reputation_grade,
                    "trend": trend,
                    "trend_slope": trend_slope,
                    "decay_rate": decay_rate,
                    "regime_at_update": regime_at_update,
                    "n_observations": n_observations,
                    "last_updated": last_updated,
                }
                return 1

            # reputation_history insert
            if "reputation_history" in s and s.startswith("insert"):
                (leader_address, reputation_score, quality_score, observation,
                 decay_rate, regime, recorded_at) = params
                self._history.append({
                    "leader_address": leader_address,
                    "reputation_score": reputation_score,
                    "quality_score": quality_score,
                    "observation": observation,
                    "decay_rate": decay_rate,
                    "regime": regime,
                    "ts": recorded_at,
                })
                return 1

            # DELETE reputation_history
            if "reputation_history" in s and "delete" in s:
                leader_address = params[0]
                before = len(self._history)
                self._history = [r for r in self._history if r["leader_address"] != leader_address]
                return before - len(self._history)

            # DELETE leader_reputation
            if "leader_reputation" in s and "delete" in s:
                leader_address = params[0]
                if leader_address in self._reputation:
                    del self._reputation[leader_address]
                    return 1
                return 0

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "leader_reputation" in s and "where leader_address" in s:
                return self._reputation.get(params[0])
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # list all reputations sorted by score desc
            if "leader_reputation" in s and "order by reputation_score" in s:
                rows = sorted(self._reputation.values(), key=lambda r: r["reputation_score"], reverse=True)
                return list(rows)

            # reputation history for a leader
            if "reputation_history" in s and "where leader_address" in s:
                leader_address = params[0]
                limit = params[1] if len(params) > 1 else 90
                rows = [r for r in self._history if r["leader_address"] == leader_address]
                rows.sort(key=lambda r: r["ts"])
                return rows[:limit]

        return []

    def close(self) -> None:
        self._closed = True


def _make_rep_db() -> ReputationDB:
    return ReputationDB(_RepMockBackend())


# ---------------------------------------------------------------------------
# Dataclass defaults
# ---------------------------------------------------------------------------


class TestDataclassDefaults:
    def test_reputation_config_defaults(self):
        cfg = ReputationConfig()
        assert cfg.alpha_calm == 0.05
        assert cfg.alpha_transition == 0.10
        assert cfg.alpha_crisis == 0.20
        assert cfg.min_observations == 3
        assert cfg.history_limit == 90
        assert cfg.trend_window == 7
        assert cfg.w_quality == 0.50
        assert cfg.w_alpha == 0.30
        assert cfg.w_execution == 0.20

    def test_leader_reputation_to_dict(self):
        rep = LeaderReputation(
            leader_address="0xabc",
            reputation_score=75.0,
            quality_score=72.0,
            reputation_grade="B",
            trend="rising",
            trend_slope=3.5,
            decay_rate=0.10,
            regime_at_update="transition",
            n_observations=10,
            last_updated="2026-03-15T00:00:00Z",
            history=[],
        )
        d = rep.to_dict()
        assert d["leader_address"] == "0xabc"
        assert d["reputation_score"] == 75.0
        assert d["reputation_grade"] == "B"
        assert d["trend"] == "rising"


# ---------------------------------------------------------------------------
# Grade and trend helpers
# ---------------------------------------------------------------------------


class TestGradeAndTrend:
    @pytest.mark.parametrize("score,expected", [
        (95.0, "A"), (80.0, "A"), (79.9, "B"), (65.0, "B"),
        (64.9, "C"), (50.0, "C"), (49.9, "D"), (35.0, "D"),
        (34.9, "F"), (0.0, "F"),
    ])
    def test_score_to_grade(self, score, expected):
        assert _score_to_grade(score) == expected

    @pytest.mark.parametrize("slope,expected", [
        (5.0, "rising"), (2.1, "rising"), (2.0, "stable"),
        (0.0, "stable"), (-2.0, "stable"), (-2.1, "declining"),
        (-10.0, "declining"),
    ])
    def test_classify_trend(self, slope, expected):
        assert _classify_trend(slope) == expected


# ---------------------------------------------------------------------------
# Regime-conditional decay
# ---------------------------------------------------------------------------


class TestRegimeDecayRates:
    def test_calm_regime(self):
        engine = ReputationEngine()
        assert engine.get_decay_rate("calm") == 0.05
        assert engine.get_decay_rate("low") == 0.05
        assert engine.get_decay_rate("stable") == 0.05

    def test_crisis_regime(self):
        engine = ReputationEngine()
        assert engine.get_decay_rate("crisis") == 0.20
        assert engine.get_decay_rate("high") == 0.20
        assert engine.get_decay_rate("volatile") == 0.20

    def test_transition_regime(self):
        engine = ReputationEngine()
        assert engine.get_decay_rate("transition") == 0.10
        assert engine.get_decay_rate("moderate") == 0.10

    def test_none_regime_defaults_to_transition(self):
        engine = ReputationEngine()
        assert engine.get_decay_rate(None) == 0.10

    def test_custom_config(self):
        cfg = ReputationConfig(alpha_calm=0.01, alpha_transition=0.05, alpha_crisis=0.30)
        engine = ReputationEngine(cfg)
        assert engine.get_decay_rate("calm") == 0.01
        assert engine.get_decay_rate("crisis") == 0.30


# ---------------------------------------------------------------------------
# EWMA update sequence
# ---------------------------------------------------------------------------


class TestEWMAUpdate:
    def test_first_observation_equals_quality(self):
        engine = ReputationEngine()
        rep = engine.update("0x1", quality_score=75.0)
        assert rep.reputation_score == 75.0
        assert rep.n_observations == 1

    def test_ewma_update_converges(self):
        engine = ReputationEngine()
        # Start at 50, feed 80 repeatedly with alpha=0.10
        engine.update("0x1", quality_score=50.0, regime="transition")
        for _ in range(50):
            rep = engine.update("0x1", quality_score=80.0, regime="transition")
        # Should converge close to 80
        assert rep.reputation_score >= 79.0

    def test_ewma_crisis_reacts_faster(self):
        """Crisis regime (alpha=0.20) should react faster than calm (alpha=0.05)."""
        engine_crisis = ReputationEngine()
        engine_calm = ReputationEngine()

        # Both start at 80
        engine_crisis.update("0x1", quality_score=80.0, regime="crisis")
        engine_calm.update("0x1", quality_score=80.0, regime="calm")

        # Feed quality=30 (drop)
        for _ in range(5):
            rep_crisis = engine_crisis.update("0x1", quality_score=30.0, regime="crisis")
            rep_calm = engine_calm.update("0x1", quality_score=30.0, regime="calm")

        # Crisis should have dropped further
        assert rep_crisis.reputation_score < rep_calm.reputation_score

    def test_ewma_manual_calculation(self):
        """Verify EWMA against hand-calculated values."""
        cfg = ReputationConfig(alpha_transition=0.20)
        engine = ReputationEngine(cfg)

        rep = engine.update("0x1", quality_score=60.0, regime="transition")
        assert rep.reputation_score == 60.0

        # Second: 0.20 * 80 + 0.80 * 60 = 16 + 48 = 64
        rep = engine.update("0x1", quality_score=80.0, regime="transition")
        assert rep.reputation_score == 64.0

        # Third: 0.20 * 70 + 0.80 * 64 = 14 + 51.2 = 65.2
        rep = engine.update("0x1", quality_score=70.0, regime="transition")
        assert rep.reputation_score == 65.2

    def test_score_clamped_0_100(self):
        engine = ReputationEngine()
        rep = engine.update("0x1", quality_score=200.0)
        assert rep.reputation_score <= 100.0

        engine2 = ReputationEngine()
        rep2 = engine2.update("0x1", quality_score=-50.0)
        assert rep2.reputation_score >= 0.0

    def test_n_observations_increments(self):
        engine = ReputationEngine()
        for i in range(10):
            rep = engine.update("0x1", quality_score=60.0)
        assert rep.n_observations == 10


# ---------------------------------------------------------------------------
# Observation blending
# ---------------------------------------------------------------------------


class TestObservationBlending:
    def test_quality_only_when_no_attribution(self):
        engine = ReputationEngine()
        obs = engine.compute_observation(75.0, attribution_alpha=None, execution_win_rate=None)
        assert obs == 75.0

    def test_blended_observation(self):
        engine = ReputationEngine()
        # w_quality=0.50, w_alpha=0.30, w_execution=0.20
        # 0.50 * 80 + 0.30 * 60 + 0.20 * (0.7 * 100) = 40 + 18 + 14 = 72
        obs = engine.compute_observation(80.0, attribution_alpha=60.0, execution_win_rate=0.7)
        assert abs(obs - 72.0) < 0.01

    def test_attribution_clamped(self):
        engine = ReputationEngine()
        obs = engine.compute_observation(50.0, attribution_alpha=200.0, execution_win_rate=0.5)
        # alpha clamped to 100: 0.50*50 + 0.30*100 + 0.20*50 = 25 + 30 + 10 = 65
        assert abs(obs - 65.0) < 0.01

    def test_update_with_attribution(self):
        engine = ReputationEngine()
        rep = engine.update("0x1", quality_score=80.0, attribution_alpha=60.0, execution_win_rate=0.7)
        # First observation = blended observation = 72.0
        assert rep.reputation_score == 72.0


# ---------------------------------------------------------------------------
# Trend computation
# ---------------------------------------------------------------------------


class TestTrendComputation:
    def test_rising_trend(self):
        engine = ReputationEngine()
        scores = [50.0, 55.0, 60.0, 65.0, 70.0, 75.0, 80.0]
        trend, slope = engine.compute_trend(scores)
        assert trend == "rising"
        assert slope > 2.0

    def test_declining_trend(self):
        engine = ReputationEngine()
        scores = [80.0, 75.0, 70.0, 65.0, 60.0, 55.0, 50.0]
        trend, slope = engine.compute_trend(scores)
        assert trend == "declining"
        assert slope < -2.0

    def test_stable_trend(self):
        engine = ReputationEngine()
        scores = [60.0, 60.5, 60.0, 59.5, 60.0, 60.5, 60.0]
        trend, slope = engine.compute_trend(scores)
        assert trend == "stable"

    def test_single_observation(self):
        engine = ReputationEngine()
        trend, slope = engine.compute_trend([60.0])
        assert trend == "stable"
        assert slope == 0.0

    def test_empty_scores(self):
        engine = ReputationEngine()
        trend, slope = engine.compute_trend([])
        assert trend == "stable"
        assert slope == 0.0

    def test_trend_window_limits(self):
        """Only last trend_window observations used."""
        cfg = ReputationConfig(trend_window=3)
        engine = ReputationEngine(cfg)
        # Long declining history, but last 3 are rising
        scores = [80, 70, 60, 50, 40, 50, 60, 70]
        trend, slope = engine.compute_trend(scores)
        assert trend == "rising"


# ---------------------------------------------------------------------------
# History management
# ---------------------------------------------------------------------------


class TestHistoryManagement:
    def test_history_populated(self):
        engine = ReputationEngine()
        engine.update("0x1", quality_score=60.0)
        engine.update("0x1", quality_score=70.0)
        rep = engine.update("0x1", quality_score=80.0)
        assert len(rep.history) == 3

    def test_history_trimmed_to_limit(self):
        cfg = ReputationConfig(history_limit=5)
        engine = ReputationEngine(cfg)
        for i in range(10):
            rep = engine.update("0x1", quality_score=50.0 + i)
        assert len(rep.history) == 5

    def test_history_contains_regime(self):
        engine = ReputationEngine()
        rep = engine.update("0x1", quality_score=60.0, regime="crisis")
        assert rep.history[-1]["regime"] == "crisis"


# ---------------------------------------------------------------------------
# ReputationDB persistence
# ---------------------------------------------------------------------------


class TestReputationDB:
    def test_db_init(self):
        db = _make_rep_db()
        assert db.list_all() == []
        db.close()

    def test_save_and_load(self):
        db = _make_rep_db()
        engine = ReputationEngine()
        rep = engine.update("0xabc", quality_score=75.0, regime="calm")
        db.save(rep)

        loaded = db.load("0xabc")
        assert loaded is not None
        assert loaded["reputation_score"] == 75.0
        assert loaded["reputation_grade"] == "B"
        db.close()

    def test_list_all(self):
        db = _make_rep_db()
        engine = ReputationEngine()
        db.save(engine.update("0x1", quality_score=80.0))
        db.save(engine.update("0x2", quality_score=60.0))

        all_reps = db.list_all()
        assert len(all_reps) == 2
        # Sorted by reputation_score DESC
        assert all_reps[0]["reputation_score"] >= all_reps[1]["reputation_score"]
        db.close()

    def test_history_persisted(self):
        db = _make_rep_db()
        engine = ReputationEngine()
        engine.update("0x1", quality_score=60.0, regime="calm")
        rep = engine.update("0x1", quality_score=70.0, regime="transition")
        db.save(rep)

        history = db.get_history("0x1")
        assert len(history) >= 1
        assert history[-1]["quality_score"] == 70.0
        db.close()

    def test_delete(self):
        db = _make_rep_db()
        engine = ReputationEngine()
        db.save(engine.update("0x1", quality_score=70.0))
        assert db.load("0x1") is not None
        assert db.delete("0x1") is True
        assert db.load("0x1") is None
        db.close()

    def test_load_nonexistent(self):
        db = _make_rep_db()
        assert db.load("0xnothing") is None
        db.close()

    def test_upsert(self):
        db = _make_rep_db()
        engine = ReputationEngine()
        db.save(engine.update("0x1", quality_score=60.0))
        db.save(engine.update("0x1", quality_score=80.0))

        loaded = db.load("0x1")
        assert loaded is not None
        # Score should reflect second update
        assert loaded["n_observations"] == 2
        db.close()


# ---------------------------------------------------------------------------
# Engine load/save roundtrip
# ---------------------------------------------------------------------------


class TestEngineDBRoundtrip:
    def test_roundtrip(self):
        db = _make_rep_db()
        engine1 = ReputationEngine()
        engine1.update("0x1", quality_score=70.0, regime="calm")
        engine1.update("0x1", quality_score=75.0, regime="transition")
        engine1.update("0x2", quality_score=55.0)
        engine1.save_to_db(db)

        engine2 = ReputationEngine()
        engine2.load_from_db(db)

        rep1 = engine2.get("0x1")
        assert rep1 is not None
        assert rep1.n_observations == 2
        assert rep1.reputation_score == engine1.get("0x1").reputation_score

        rep2 = engine2.get("0x2")
        assert rep2 is not None
        assert rep2.reputation_score == 55.0
        db.close()


# ---------------------------------------------------------------------------
# Prometheus gauge
# ---------------------------------------------------------------------------


class TestPrometheusGauge:
    def test_gauge_registered(self):
        from mentat.api.prometheus import LEADER_REPUTATION_SCORE
        assert LEADER_REPUTATION_SCORE is not None

    def test_update_sets_gauge(self):
        from mentat.api.prometheus import LEADER_REPUTATION_SCORE, REGISTRY

        engine = ReputationEngine()
        engine.update("0xtest_gauge", quality_score=88.0)

        # Verify the gauge was set (collect and check)
        value = REGISTRY.get_sample_value(
            "mentat_leader_reputation_score",
            {"leader_address": "0xtest_gauge"},
        )
        assert value == 88.0


# ---------------------------------------------------------------------------
# get / list_all
# ---------------------------------------------------------------------------


class TestGetAndList:
    def test_get_returns_none_for_unknown(self):
        engine = ReputationEngine()
        assert engine.get("0xunknown") is None

    def test_list_all_empty(self):
        engine = ReputationEngine()
        assert engine.list_all() == []

    def test_list_all_returns_all(self):
        engine = ReputationEngine()
        engine.update("0x1", quality_score=80.0)
        engine.update("0x2", quality_score=60.0)
        assert len(engine.list_all()) == 2


# ---------------------------------------------------------------------------
# Staleness and attribution blending
# ---------------------------------------------------------------------------


class TestStalenessWarning:
    def test_fresh_reputation_not_stale(self):
        """A reputation just created should have an age well under 1 hour."""
        engine = ReputationEngine()
        rep = engine.update("0x1", quality_score=75.0)
        from datetime import datetime, timezone
        last = datetime.fromisoformat(rep.last_updated)
        age_hours = (datetime.now(timezone.utc) - last).total_seconds() / 3600
        assert age_hours < 1

    def test_observation_blending_in_update(self):
        """Verify attribution data flows through to EWMA when provided."""
        engine = ReputationEngine()

        # First update with quality only — initialises reputation to 80.0
        rep1 = engine.update("0x1", quality_score=80.0)
        assert rep1.reputation_score == 80.0

        # Second update with attribution + execution data.
        # Blended observation = 0.50*80 + 0.30*60 + 0.20*(0.7*100)
        #                     = 40 + 18 + 14 = 72
        # EWMA (alpha_transition=0.10): 0.10*72 + 0.90*80 = 7.2 + 72.0 = 79.2
        rep2 = engine.update(
            "0x1", quality_score=80.0,
            attribution_alpha=60.0, execution_win_rate=0.7,
        )
        assert rep2.reputation_score == 79.2
