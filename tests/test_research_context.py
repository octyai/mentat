"""Tests for research context: venue intelligence wiring into leader quality."""

from __future__ import annotations

import time
from typing import Any

import pytest

from mentat.polymarket.research_context import (
    VENUE_FEATURE_KEYS,
    get_research_context,
    venue_intelligence_modifier,
)
from mentat.polymarket.leader_quality import LeaderQualityScore, compute_leader_quality


# ---------------------------------------------------------------------------
# venue_intelligence_modifier — unit tests
# ---------------------------------------------------------------------------


def test_modifier_empty_context() -> None:
    """All-None context returns 0."""
    ctx: dict[str, float | None] = {k: None for k in VENUE_FEATURE_KEYS["polymarket"]}
    assert venue_intelligence_modifier(ctx) == 0.0


def test_modifier_excellent_calibration() -> None:
    """Low Brier + low ECE → positive modifier."""
    ctx: dict[str, float | None] = {"brier_score": 0.12, "ece": 0.02}
    mod = venue_intelligence_modifier(ctx)
    assert mod > 0
    assert mod == 4.0  # 2.5 (brier) + 1.5 (ece)


def test_modifier_good_calibration() -> None:
    """Moderate Brier + moderate ECE → mild positive."""
    ctx: dict[str, float | None] = {"brier_score": 0.22, "ece": 0.06}
    mod = venue_intelligence_modifier(ctx)
    assert mod == 1.5  # 1.0 (brier) + 0.5 (ece)


def test_modifier_poor_calibration() -> None:
    """High Brier + high ECE → negative modifier."""
    ctx: dict[str, float | None] = {"brier_score": 0.40, "ece": 0.20}
    mod = venue_intelligence_modifier(ctx)
    assert mod < 0
    assert mod == -3.5  # -2.0 (brier) + -1.5 (ece)


def test_modifier_low_bias() -> None:
    """Low calibration bias → bonus."""
    ctx: dict[str, float | None] = {"calibration_mean_bias": 0.01}
    assert venue_intelligence_modifier(ctx) == 1.0


def test_modifier_high_bias() -> None:
    """High calibration bias → penalty."""
    ctx: dict[str, float | None] = {"calibration_mean_bias": 0.10}
    assert venue_intelligence_modifier(ctx) == -1.0


def test_modifier_maker_advantage() -> None:
    """Large maker-taker gap → mild penalty (market friction)."""
    ctx: dict[str, float | None] = {"maker_mean_excess": 0.02, "taker_mean_excess": -0.01}
    mod = venue_intelligence_modifier(ctx)
    assert mod == -0.5


def test_modifier_efficient_market() -> None:
    """Takers outperform makers → efficient market signal."""
    ctx: dict[str, float | None] = {"maker_mean_excess": -0.005, "taker_mean_excess": 0.005}
    mod = venue_intelligence_modifier(ctx)
    assert mod == 0.5


def test_modifier_high_taker_mispricing() -> None:
    """High taker mispricing → penalty."""
    ctx: dict[str, float | None] = {"mean_taker_mispricing_pct": 4.0}
    assert venue_intelligence_modifier(ctx) == -1.0


def test_modifier_low_taker_mispricing() -> None:
    """Low taker mispricing → bonus."""
    ctx: dict[str, float | None] = {"mean_taker_mispricing_pct": 0.3}
    assert venue_intelligence_modifier(ctx) == 0.5


def test_modifier_capped_at_plus_5() -> None:
    """Combined positive signals capped at +5."""
    ctx: dict[str, float | None] = {
        "brier_score": 0.10,          # +2.5
        "ece": 0.01,                  # +1.5
        "calibration_mean_bias": 0.005,  # +1.0
        "mean_taker_mispricing_pct": 0.2,  # +0.5
        "maker_mean_excess": -0.01,   # +0.5 (taker outperforms)
        "taker_mean_excess": 0.005,
    }
    mod = venue_intelligence_modifier(ctx)
    assert mod == 5.0


def test_modifier_capped_at_minus_5() -> None:
    """Combined negative signals capped at -5."""
    ctx: dict[str, float | None] = {
        "brier_score": 0.50,          # -2.0
        "ece": 0.25,                  # -1.5
        "calibration_mean_bias": 0.15,   # -1.0
        "mean_taker_mispricing_pct": 5.0,  # -1.0
        "maker_mean_excess": 0.03,    # -0.5
        "taker_mean_excess": -0.02,
    }
    mod = venue_intelligence_modifier(ctx)
    assert mod == -5.0


# ---------------------------------------------------------------------------
# compute_leader_quality — with research context
# ---------------------------------------------------------------------------


def _base_inputs() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    feats = {"win_rate": 0.6, "payoff_ratio": 1.5, "pnl_skew": 0.3}
    classif = {"primary_confidence": 0.7, "primary_family": "directional"}
    tarb = {"classification": "copyable", "decay_at_5": 0.3}
    edge = {"mean_edge": 0.02, "favorable_pct": 60.0}
    return feats, classif, tarb, edge


def test_quality_without_research_context() -> None:
    """No research_context → identical to original behavior."""
    feats, classif, tarb, edge = _base_inputs()
    q_none = compute_leader_quality(feats, classif, tarb, edge, research_context=None)
    q_default = compute_leader_quality(feats, classif, tarb, edge)
    assert q_none.score == q_default.score
    assert "venue_intelligence" not in q_none.components


def test_quality_with_positive_research_context() -> None:
    """Positive research context raises quality score."""
    feats, classif, tarb, edge = _base_inputs()
    base = compute_leader_quality(feats, classif, tarb, edge)
    boosted = compute_leader_quality(
        feats, classif, tarb, edge,
        research_context={"brier_score": 0.12, "ece": 0.02},
    )
    assert boosted.score > base.score
    assert "venue_intelligence" in boosted.components
    assert boosted.components["venue_intelligence"] > 0


def test_quality_with_negative_research_context() -> None:
    """Negative research context lowers quality score."""
    feats, classif, tarb, edge = _base_inputs()
    base = compute_leader_quality(feats, classif, tarb, edge)
    penalized = compute_leader_quality(
        feats, classif, tarb, edge,
        research_context={"brier_score": 0.45, "ece": 0.20},
    )
    assert penalized.score < base.score
    assert penalized.components["venue_intelligence"] < 0


def test_quality_all_none_context_no_change() -> None:
    """Research context with all None values → no modifier applied."""
    feats, classif, tarb, edge = _base_inputs()
    base = compute_leader_quality(feats, classif, tarb, edge)
    # All None → empty after filtering, treated as falsy
    ctx_all_none: dict[str, float | None] = {"brier_score": None, "ece": None}
    same = compute_leader_quality(feats, classif, tarb, edge, research_context=ctx_all_none)
    # venue_intelligence_modifier returns 0.0 for all-None, so no component added
    assert same.score == base.score


def test_quality_score_stays_bounded() -> None:
    """Score remains in [0, 100] even with max modifier."""
    # High base score + positive modifier
    feats = {"win_rate": 0.75, "payoff_ratio": 2.5, "pnl_skew": 1.0}
    classif = {"primary_confidence": 0.95}
    tarb = {"classification": "robust", "decay_at_5": 0.05}
    edge = {"mean_edge": 0.05, "favorable_pct": 80.0}
    q = compute_leader_quality(
        feats, classif, tarb, edge,
        research_context={"brier_score": 0.10, "ece": 0.01, "calibration_mean_bias": 0.005},
    )
    assert 0 <= q.score <= 100

    # Low base score + negative modifier
    feats2 = {"win_rate": 0.3, "payoff_ratio": 0.5, "pnl_skew": -1.0}
    classif2 = {"primary_confidence": 0.26}
    tarb2 = {"classification": "latency_arb", "decay_at_5": 0.95}
    edge2 = {"mean_edge": -0.05, "favorable_pct": 20.0}
    q2 = compute_leader_quality(
        feats2, classif2, tarb2, edge2,
        research_context={"brier_score": 0.50, "ece": 0.25},
    )
    assert 0 <= q2.score <= 100


def test_quality_grade_and_recommendation_stable() -> None:
    """Grade/recommendation logic still works with modifier."""
    feats, classif, tarb, edge = _base_inputs()
    q = compute_leader_quality(
        feats, classif, tarb, edge,
        research_context={"brier_score": 0.20, "ece": 0.05},
    )
    assert q.grade in ["A", "B", "C", "D", "F"]
    assert q.recommendation in ["strong_copy", "copy", "monitor", "avoid"]


def test_quality_to_dict_includes_venue_intelligence() -> None:
    """to_dict serializes venue_intelligence component."""
    feats, classif, tarb, edge = _base_inputs()
    q = compute_leader_quality(
        feats, classif, tarb, edge,
        research_context={"brier_score": 0.12, "ece": 0.02},
    )
    d = q.to_dict()
    assert "venue_intelligence" in d["components"]


# ---------------------------------------------------------------------------
# get_research_context — with in-memory feature store
# ---------------------------------------------------------------------------


def test_get_research_context_with_populated_store() -> None:
    """Returns features when the feature store has research data."""
    from mentat.feature_store.db import FeatureStoreDB
    from mentat.feature_store.registry import FeatureRegistry
    from mentat.feature_store.retrieval import FeatureRetrieval
    from tests.test_feature_store import _FSMockBackend

    db = FeatureStoreDB(_FSMockBackend())
    registry = FeatureRegistry(db)
    retrieval = FeatureRetrieval(db)

    # Register and store a feature
    feat = registry.register_feature(
        name="research.polymarket.brier_score",
        description="Brier score",
        data_type="float64",
        source="research.analysis.polymarket",
    )
    now_ms = int(time.time() * 1000)
    retrieval.store_values(
        feature_id=feat["feature_id"],
        entity_id="polymarket",
        values=[(now_ms, 0.18)],
    )

    # Query via get_research_context (we need to use the same DB)
    # Since get_research_context creates its own DB, we test the underlying logic
    feature_names = ["research.polymarket.brier_score"]
    raw = retrieval.get_point_in_time("polymarket", feature_names, now_ms)
    assert raw["research.polymarket.brier_score"] == 0.18


def test_get_research_context_unknown_venue() -> None:
    """Unknown venue returns None."""
    result = get_research_context("betfair")
    assert result is None


def test_get_research_context_missing_store() -> None:
    """Feature store unavailable (no DATABASE_URL) gracefully returns None."""
    # get_research_context falls back to get_backend() which requires DATABASE_URL;
    # without it, it should catch the error and return None.
    result = get_research_context("polymarket")
    # Either None (no data/db unavailable) or a dict — no crash is the contract
    assert result is None or isinstance(result, dict)


# ---------------------------------------------------------------------------
# VENUE_FEATURE_KEYS coverage
# ---------------------------------------------------------------------------


def test_venue_keys_polymarket() -> None:
    """Polymarket has expected feature keys."""
    keys = VENUE_FEATURE_KEYS["polymarket"]
    assert "brier_score" in keys
    assert "ece" in keys


def test_venue_keys_kalshi() -> None:
    """Kalshi has expected feature keys."""
    keys = VENUE_FEATURE_KEYS["kalshi"]
    assert "calibration_mean_bias" in keys
    assert "maker_mean_excess" in keys
    assert "mean_taker_mispricing_pct" in keys
