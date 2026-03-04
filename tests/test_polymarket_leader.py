# Tests for Polymarket leader classification + temporal-arb scoring (PRDM2).

import json

import numpy as np
import pandas as pd
import pytest

from mentat.polymarket.leader_features import compute_leader_features
from mentat.polymarket.classifier import (
    FAMILY_A, FAMILY_B, FAMILY_C, FAMILY_D,
    ClassificationResult, classify_leader,
)
from mentat.polymarket.temporal_arb import (
    TemporalArbResult, copy_survivability_curve, temporal_arb_score,
)
from mentat.polymarket.fair_value import MarketMeta
from mentat.polymarket.features import compute_polymarket_features
from mentat.polymarket.bundle import build_polymarket_bundle
from mentat.export.artifact_schema import BundleType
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


def _enrich_trades(n=200):
    """Helper: normalize + feature-enrich trade data."""
    trades = _make_trade_data(n)
    spot_px, spot_ts = _make_spot_data(300)
    meta = MarketMeta(strike=50_000, expiry_ts_ms=1709100000000)
    enriched, features = compute_polymarket_features(trades, meta, spot_px, spot_ts)
    return enriched


# ──── Leader features ────


def test_leader_features_basic() -> None:
    """compute_leader_features returns expected keys."""
    df = _enrich_trades(100)
    feats = compute_leader_features(df)
    assert feats["n_trades"] == 100
    assert "holding_time_med_ms" in feats
    assert "buy_ratio" in feats
    assert "win_rate" in feats


def test_leader_features_empty() -> None:
    """Empty DataFrame returns n_trades=0."""
    df = pd.DataFrame(columns=["side", "realized_pnl"])
    feats = compute_leader_features(df)
    assert feats["n_trades"] == 0


def test_leader_features_vol_profile() -> None:
    """Vol profile features are computed when vol data exists."""
    df = _enrich_trades(200)
    feats = compute_leader_features(df)
    assert "vol_pctl_mean" in feats
    assert "high_vol_pct" in feats
    assert 0.0 <= feats["high_vol_pct"] <= 1.0


def test_leader_features_edge_profile() -> None:
    """Edge features are computed."""
    df = _enrich_trades(200)
    feats = compute_leader_features(df)
    assert "mean_edge" in feats
    assert "edge_positive_pct" in feats


# ──── Classification ────


def test_classify_leader_returns_result() -> None:
    """classify_leader returns a ClassificationResult."""
    df = _enrich_trades(200)
    feats = compute_leader_features(df)
    result = classify_leader(feats)
    assert isinstance(result, ClassificationResult)
    assert result.primary_family in [FAMILY_A, FAMILY_B, FAMILY_C, FAMILY_D]
    assert 0 <= result.primary_confidence <= 1


def test_classify_leader_too_few_trades() -> None:
    """Fewer than 10 trades → uncertain."""
    feats = {"n_trades": 5}
    result = classify_leader(feats)
    assert result.primary_family == "uncertain"
    assert result.primary_confidence == 0.0


def test_classify_leader_scores_sum_to_one() -> None:
    """Family scores sum to ~1.0."""
    df = _enrich_trades(200)
    feats = compute_leader_features(df)
    result = classify_leader(feats)
    total = sum(result.scores.values())
    assert abs(total - 1.0) < 0.01


def test_classify_leader_has_evidence() -> None:
    """Classification has evidence list."""
    df = _enrich_trades(200)
    feats = compute_leader_features(df)
    result = classify_leader(feats)
    assert isinstance(result.evidence, list)


def test_classify_leader_to_dict() -> None:
    """to_dict serializes correctly."""
    df = _enrich_trades(200)
    feats = compute_leader_features(df)
    result = classify_leader(feats)
    d = result.to_dict()
    assert "primary_family" in d
    assert "scores" in d
    assert "evidence" in d
    assert "recommendation" in d


# ──── Temporal arb ────


def test_copy_survivability_curve_shape() -> None:
    """Survivability curve returns correct shape."""
    df = _enrich_trades(200)
    delays, ev_curve = copy_survivability_curve(df, max_delay_steps=10)
    assert len(delays) == 11
    assert len(ev_curve) == 11
    assert delays[0] == 0


def test_copy_survivability_curve_base_ev() -> None:
    """Base EV (delay=0) is the mean PnL."""
    df = _enrich_trades(200)
    delays, ev_curve = copy_survivability_curve(df, max_delay_steps=5)
    expected_base = float(df["realized_pnl"].mean())
    assert abs(ev_curve[0] - expected_base) < 1e-6


def test_temporal_arb_score_classification() -> None:
    """temporal_arb_score returns valid classification."""
    delays = list(range(11))
    ev_curve = [10.0, 9.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0, 0.5]
    result = temporal_arb_score(delays, ev_curve)
    assert isinstance(result, TemporalArbResult)
    assert result.classification in ["latency_arb", "copyable", "robust", "uncertain"]


def test_temporal_arb_score_latency_arb() -> None:
    """Rapid EV collapse → latency_arb classification."""
    delays = list(range(6))
    ev_curve = [10.0, 3.0, 1.0, 0.5, 0.2, 0.1]  # >50% decay at step 2
    result = temporal_arb_score(delays, ev_curve)
    assert result.classification == "latency_arb"


def test_temporal_arb_score_zero_ev() -> None:
    """Zero base EV → uncertain."""
    delays = list(range(6))
    ev_curve = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    result = temporal_arb_score(delays, ev_curve)
    assert result.classification == "uncertain"


def test_temporal_arb_to_dict() -> None:
    """to_dict serializes correctly."""
    delays = list(range(6))
    ev_curve = [10.0, 9.0, 8.0, 7.0, 6.0, 5.0]
    result = temporal_arb_score(delays, ev_curve)
    d = result.to_dict()
    assert "delays" in d
    assert "ev_curve" in d
    assert "classification" in d
    assert "decay_at_2" in d


# ──── Extended bundle ────


def test_bundle_includes_leader_classification(tmp_path) -> None:
    """Bundle includes leader_classification.json."""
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

    assert (bundle_dir / "leader_classification.json").is_file()
    data = json.loads((bundle_dir / "leader_classification.json").read_text())
    assert "primary_family" in data
    assert "scores" in data
    assert "leader_features" in data


def test_bundle_includes_temporal_arb(tmp_path) -> None:
    """Bundle includes temporal_arb.json."""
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

    assert (bundle_dir / "temporal_arb.json").is_file()
    data = json.loads((bundle_dir / "temporal_arb.json").read_text())
    assert "classification" in data
    assert "ev_curve" in data
    assert "decay_at_2" in data


def test_bundle_report_has_leader_sections(tmp_path) -> None:
    """Report includes leader classification and temporal-arb sections."""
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
    assert "## Leader Classification" in report
    assert "## Temporal Arbitrage Profile" in report


def test_bundle_still_validates_with_leader(tmp_path) -> None:
    """Bundle with leader outputs still passes validation."""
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
    assert bundle.bundle_type == BundleType.POLYMARKET_EDGE


class TestClassifyLeaderML:
    """T2-T3: ML inference path and method field."""

    def test_heuristic_has_method_field(self):
        from mentat.polymarket.classifier import classify_leader
        features = {"n_trades": 50, "win_rate": 0.6, "mean_edge": 0.02, "edge_positive_pct": 0.6}
        result = classify_leader(features)
        assert result.method == "heuristic"
        assert "method" in result.to_dict()

    def test_classify_leader_ml_fallback(self):
        from mentat.polymarket.classifier import classify_leader_ml
        features = {"n_trades": 50, "win_rate": 0.6, "mean_edge": 0.02, "edge_positive_pct": 0.6}
        # No model path → falls back to heuristic
        result = classify_leader_ml(features)
        assert result.method == "heuristic"

    def test_classify_leader_ml_missing_model(self, tmp_path):
        from mentat.polymarket.classifier import classify_leader_ml
        features = {"n_trades": 50, "win_rate": 0.6, "mean_edge": 0.02}
        result = classify_leader_ml(features, model_path=tmp_path / "nonexistent.onnx")
        assert result.method == "heuristic"
