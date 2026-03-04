# Tests for Polymarket config recommendations + leader quality (PRDM3).

import json

import numpy as np
import pandas as pd
import pytest

from mentat.polymarket.config_recommender import ConfigRecommendation, recommend_config
from mentat.polymarket.leader_quality import LeaderQualityScore, compute_leader_quality
from mentat.polymarket.bundle import build_polymarket_bundle
from mentat.export.bundle_validator import validate_bundle


def _make_trade_data(n: int = 200, seed: int = 42) -> pd.DataFrame:
    rng = np.random.RandomState(seed)
    base_ts = 1709000000000
    deltas = rng.exponential(scale=60_000, size=n).astype(np.int64)
    timestamps = base_ts + np.cumsum(deltas)
    slugs = rng.choice(["btc-up-15m", "btc-down-15m"], size=n, p=[0.6, 0.4])
    prices = rng.uniform(0.1, 0.9, size=n).round(3)
    sizes = rng.uniform(10, 500, size=n).round(2)
    win_prob = 0.3 + 0.4 * prices
    wins = rng.random(n) < win_prob
    pnls = np.where(wins, rng.uniform(10, 100, n), rng.uniform(-100, -10, n)).round(4)
    sides = rng.choice(["buy", "sell"], size=n, p=[0.6, 0.4])
    return pd.DataFrame({
        "timestamp": timestamps, "slug": slugs, "avg_price": prices,
        "total_bought": sizes, "realized_pnl": pnls, "side": sides,
    })


def _make_spot_data(n: int = 500, seed: int = 42):
    rng = np.random.RandomState(seed)
    base_ts = 1708999000000
    timestamps = base_ts + np.arange(n) * 30_000
    log_returns = rng.normal(0, 0.001, size=n)
    prices = 50_000 * np.exp(np.cumsum(log_returns))
    return prices, timestamps


# ──── Config recommender tests ────


def test_recommend_config_returns_result() -> None:
    """recommend_config returns a ConfigRecommendation."""
    edge = {"mean_edge": 0.03, "favorable_pct": 60.0}
    classification = {"primary_family": "directional", "primary_confidence": 0.6}
    tarb = {"classification": "copyable", "decay_at_5": 0.3}
    stats = {"n_trades": 200, "total_volume": 50_000, "span_days": 7, "win_rate": 0.55}
    rec = recommend_config(edge, classification, tarb, stats)
    assert isinstance(rec, ConfigRecommendation)
    assert rec.drift_tier > 0
    assert rec.min_liquidity > 0
    assert rec.throttle_target >= 1


def test_recommend_config_thin_edge() -> None:
    """Thin edge → tight drift."""
    edge = {"mean_edge": 0.005, "favorable_pct": 52.0}
    classification = {"primary_family": "mean_reversion"}
    tarb = {"classification": "copyable"}
    stats = {"n_trades": 100, "total_volume": 10_000, "span_days": 5, "win_rate": 0.5}
    rec = recommend_config(edge, classification, tarb, stats)
    assert rec.drift_tier <= 0.01


def test_recommend_config_large_edge() -> None:
    """Large edge → wider drift."""
    edge = {"mean_edge": 0.06, "favorable_pct": 70.0}
    classification = {"primary_family": "directional"}
    tarb = {"classification": "robust"}
    stats = {"n_trades": 200, "total_volume": 200_000, "span_days": 10, "win_rate": 0.6}
    rec = recommend_config(edge, classification, tarb, stats)
    assert rec.drift_tier >= 0.02


def test_recommend_config_latency_arb_low_budget() -> None:
    """Latency arb → minimal daily budget."""
    edge = {"mean_edge": 0.01}
    classification = {"primary_family": "breakout"}
    tarb = {"classification": "latency_arb"}
    stats = {"n_trades": 50, "total_volume": 5_000, "span_days": 3, "win_rate": 0.45}
    rec = recommend_config(edge, classification, tarb, stats, starting_equity=100_000)
    assert rec.daily_deploy_budget <= 2_000  # 1% of 100k


def test_recommend_config_to_dict() -> None:
    """to_dict serializes all fields."""
    edge = {"mean_edge": 0.02}
    classification = {"primary_family": "directional"}
    tarb = {"classification": "copyable"}
    stats = {"n_trades": 100, "total_volume": 20_000, "span_days": 5, "win_rate": 0.5}
    rec = recommend_config(edge, classification, tarb, stats)
    d = rec.to_dict()
    assert "drift_tier" in d
    assert "min_liquidity" in d
    assert "max_spread" in d
    assert "throttle_target" in d
    assert "daily_deploy_budget" in d
    assert "rationale" in d


# ──── Leader quality tests ────


def test_leader_quality_returns_score() -> None:
    """compute_leader_quality returns a LeaderQualityScore."""
    feats = {"win_rate": 0.6, "payoff_ratio": 1.5, "pnl_skew": 0.3}
    classif = {"primary_confidence": 0.7, "primary_family": "directional"}
    tarb = {"classification": "copyable", "decay_at_5": 0.3}
    edge = {"mean_edge": 0.02, "favorable_pct": 60.0}
    q = compute_leader_quality(feats, classif, tarb, edge)
    assert isinstance(q, LeaderQualityScore)
    assert 0 <= q.score <= 100
    assert q.grade in ["A", "B", "C", "D", "F"]


def test_leader_quality_high_score() -> None:
    """Strong leader → high score."""
    feats = {"win_rate": 0.7, "payoff_ratio": 2.0, "pnl_skew": 0.5}
    classif = {"primary_confidence": 0.9}
    tarb = {"classification": "robust", "decay_at_5": 0.1}
    edge = {"mean_edge": 0.05, "favorable_pct": 75.0}
    q = compute_leader_quality(feats, classif, tarb, edge)
    assert q.score >= 60
    assert q.grade in ["A", "B"]


def test_leader_quality_low_score() -> None:
    """Weak leader → low score."""
    feats = {"win_rate": 0.35, "payoff_ratio": 0.5, "pnl_skew": -1.0}
    classif = {"primary_confidence": 0.25}
    tarb = {"classification": "latency_arb", "decay_at_5": 0.9}
    edge = {"mean_edge": -0.03, "favorable_pct": 30.0}
    q = compute_leader_quality(feats, classif, tarb, edge)
    assert q.score < 40
    assert q.recommendation in ["monitor", "avoid"]


def test_leader_quality_to_dict() -> None:
    """to_dict serializes correctly."""
    feats = {"win_rate": 0.5, "payoff_ratio": 1.0, "pnl_skew": 0.0}
    classif = {"primary_confidence": 0.5}
    tarb = {"classification": "copyable", "decay_at_5": 0.4}
    edge = {"mean_edge": 0.01, "favorable_pct": 55.0}
    q = compute_leader_quality(feats, classif, tarb, edge)
    d = q.to_dict()
    assert "score" in d
    assert "grade" in d
    assert "components" in d
    assert "recommendation" in d


# ──── Extended bundle integration ────


def test_bundle_includes_config_recommendation(tmp_path) -> None:
    """Bundle includes config_recommendation.json."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)
    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(), spot_timestamps=spot_ts.tolist(),
        strike=50_000, expiry_ts_ms=1709100000000,
    )

    assert (bundle_dir / "config_recommendation.json").is_file()
    data = json.loads((bundle_dir / "config_recommendation.json").read_text())
    assert "drift_tier" in data
    assert "daily_deploy_budget" in data
    assert "rationale" in data


def test_bundle_includes_leader_quality(tmp_path) -> None:
    """Bundle includes leader_quality.json."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)
    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(), spot_timestamps=spot_ts.tolist(),
        strike=50_000, expiry_ts_ms=1709100000000,
    )

    assert (bundle_dir / "leader_quality.json").is_file()
    data = json.loads((bundle_dir / "leader_quality.json").read_text())
    assert "score" in data
    assert "grade" in data
    assert "components" in data


def test_bundle_report_has_config_sections(tmp_path) -> None:
    """Report includes config recommendation and quality sections."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)
    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(), spot_timestamps=spot_ts.tolist(),
        strike=50_000, expiry_ts_ms=1709100000000,
    )

    report = (bundle_dir / "report.md").read_text()
    assert "## Leader Quality Score" in report
    assert "## Config Recommendations" in report


def test_full_bundle_validates(tmp_path) -> None:
    """Full bundle with all outputs passes validation."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)
    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(), spot_timestamps=spot_ts.tolist(),
        strike=50_000, expiry_ts_ms=1709100000000,
    )

    bundle = validate_bundle(bundle_dir)
    # Check all expected files
    files = bundle.files
    assert "edge_summary.json" in files
    assert "leader_classification.json" in files
    assert "temporal_arb.json" in files
    assert "config_recommendation.json" in files
    assert "leader_quality.json" in files
