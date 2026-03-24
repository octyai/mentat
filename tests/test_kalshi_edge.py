# Tests for Kalshi leader features, classifier, bundle (Phase 4 Step 2 PRDM2).

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


def _make_enriched_kalshi_df(n: int = 50) -> pd.DataFrame:
    np.random.seed(42)
    df = pd.DataFrame({
        "event_ts_ms": list(range(1000, 1000 + n)),
        "price": np.random.uniform(0.1, 0.9, n),
        "side": np.random.choice(["buy", "sell"], n),
        "size": np.random.randint(1, 20, n).astype(float),
        "market_id": np.random.choice(["KXBTC", "KXETH", "KXPOL"], n),
        "fee": [0.07] * n,
        "edge": np.random.uniform(-0.1, 0.1, n),
        "favorable": np.random.choice([True, False], n),
        "fair_prob": np.random.uniform(0.2, 0.8, n),
        "expiry_proximity": np.linspace(0, 1, n),
        "fee_pct_of_price": np.random.uniform(0.05, 0.5, n),
    })
    return df


class TestKalshiLeaderFeatures:
    def test_basic_features(self):
        from mentat.kalshi.leader_features import compute_kalshi_leader_features
        df = _make_enriched_kalshi_df()
        feats = compute_kalshi_leader_features(df)
        assert feats["n_trades"] == 50
        assert "mean_edge" in feats
        assert "avg_fee_pct" in feats
        assert "resolution_accuracy" in feats

    def test_empty(self):
        from mentat.kalshi.leader_features import compute_kalshi_leader_features
        df = pd.DataFrame()
        feats = compute_kalshi_leader_features(df)
        assert feats["n_trades"] == 0

    def test_market_concentration(self):
        from mentat.kalshi.leader_features import compute_kalshi_leader_features
        df = _make_enriched_kalshi_df()
        feats = compute_kalshi_leader_features(df)
        assert feats["n_markets"] >= 1
        assert 0 < feats["market_concentration"] <= 1

    def test_timing_features(self):
        from mentat.kalshi.leader_features import compute_kalshi_leader_features
        df = _make_enriched_kalshi_df()
        feats = compute_kalshi_leader_features(df)
        assert "avg_entry_proximity" in feats
        assert "late_entry_pct" in feats
        assert "early_entry_pct" in feats


class TestKalshiClassifier:
    def test_classify_basic(self):
        from mentat.kalshi.classifier import classify_kalshi_leader, KALSHI_FAMILIES
        feats = {
            "n_trades": 100,
            "resolution_accuracy": 0.65,
            "early_entry_pct": 0.4,
            "late_entry_pct": 0.1,
            "n_markets": 5,
            "buy_ratio": 0.5,
            "size_consistency": 0.8,
            "market_concentration": 0.2,
            "mean_edge": 0.02,
            "edge_positive_pct": 0.6,
            "fee_drag": 0.05,
            "price_extremeness": 0.1,
        }
        result = classify_kalshi_leader(feats)
        assert result.primary_family in KALSHI_FAMILIES or result.primary_family == "uncertain"
        assert 0 <= result.primary_confidence <= 1

    def test_insufficient_trades(self):
        from mentat.kalshi.classifier import classify_kalshi_leader
        result = classify_kalshi_leader({"n_trades": 3})
        assert result.primary_family == "uncertain"
        assert result.primary_confidence == 0.0

    def test_late_scalper_profile(self):
        from mentat.kalshi.classifier import classify_kalshi_leader
        feats = {
            "n_trades": 100,
            "late_entry_pct": 0.7,
            "early_entry_pct": 0.05,
            "price_extremeness": 0.4,
            "resolution_accuracy": 0.5,
            "buy_ratio": 0.7,
            "n_markets": 2,
            "market_concentration": 0.5,
            "size_consistency": 0.5,
            "fee_drag": 0.2,
            "mean_edge": 0.0,
            "edge_positive_pct": 0.5,
        }
        result = classify_kalshi_leader(feats)
        assert result.primary_family == "late_scalper"

    def test_to_dict(self):
        from mentat.kalshi.classifier import classify_kalshi_leader
        feats = {"n_trades": 50, "resolution_accuracy": 0.6, "buy_ratio": 0.5, "mean_edge": 0.01, "edge_positive_pct": 0.55}
        result = classify_kalshi_leader(feats)
        d = result.to_dict()
        assert "primary_family" in d
        assert "scores" in d

    def test_recommendation_copy(self):
        from mentat.kalshi.classifier import classify_kalshi_leader
        feats = {"n_trades": 50, "mean_edge": 0.05, "edge_positive_pct": 0.7}
        result = classify_kalshi_leader(feats)
        assert result.recommendation == "copy"

    def test_recommendation_dont_copy(self):
        from mentat.kalshi.classifier import classify_kalshi_leader
        feats = {"n_trades": 50, "mean_edge": -0.05, "edge_positive_pct": 0.2}
        result = classify_kalshi_leader(feats)
        assert result.recommendation == "dont_copy"


class TestKalshiBundle:
    def test_build_bundle(self, tmp_path: Path):
        from mentat.kalshi import KalshiMarketMeta
        from mentat.kalshi.bundle import build_kalshi_bundle
        trades = [
            {"created_time": "2026-01-15T10:30:00Z", "yes_price": 65, "count": 10, "taker_side": "yes"},
            {"created_time": "2026-01-15T10:31:00Z", "yes_price": 40, "count": 5, "taker_side": "no"},
        ] * 10  # 20 trades
        meta = KalshiMarketMeta(ticker="KXBTC-24MAR", category="crypto", expiry_ts_ms=1711324800000)
        out = tmp_path / "bundle"
        result = build_kalshi_bundle(trades, out, market_meta=meta)
        assert result.is_dir()
        assert (result / "bundle.json").is_file()
        assert (result / "edge_summary.json").is_file()
        assert (result / "report.md").is_file()

    def test_build_bundle_no_meta(self, tmp_path: Path):
        from mentat.kalshi.bundle import build_kalshi_bundle
        trades = [{"created_time": "2026-01-15T10:30:00Z", "yes_price": 50, "count": 1, "taker_side": "yes"}] * 5
        out = tmp_path / "bundle2"
        result = build_kalshi_bundle(trades, out)
        assert result.is_dir()

    def test_generate_report(self):
        from mentat.kalshi.bundle import generate_kalshi_edge_report
        report = generate_kalshi_edge_report(
            {"n_trades": 10, "favorable_pct": 60.0, "mean_edge": 0.01, "net_edge": 0.1, "breakeven_edge": 0.14, "total_fee": 0.70},
            {"ticker": "TEST", "category": "crypto", "fee_per_contract": 0.07},
            ["feat1", "feat2"],
            classification={"primary_family": "event_predictor", "primary_confidence": 0.7, "recommendation": "copy"},
        )
        assert "Kalshi Edge Report" in report
        assert "TEST" in report


class TestCrossVenueComparison:
    def test_basic_comparison(self):
        from mentat.backtest.cross_venue import compare_venue_strategies
        metrics = [
            {"venue": "polymarket", "sharpe": 1.5, "net_pnl": 100, "avg_cost_ticks": 2.0, "fee_rate": 0.02},
            {"venue": "kalshi", "sharpe": 1.2, "net_pnl": 80, "avg_cost_ticks": 1.0, "fee_rate": 0.07},
        ]
        result = compare_venue_strategies(metrics)
        assert result.best_venue == "polymarket"
        assert result.sharpe_delta > 0

    def test_empty(self):
        from mentat.backtest.cross_venue import compare_venue_strategies
        result = compare_venue_strategies([])
        assert result.best_venue == "none"

    def test_to_dict(self):
        from mentat.backtest.cross_venue import compare_venue_strategies
        metrics = [{"venue": "a", "sharpe": 1.0, "net_pnl": 50, "avg_cost_ticks": 0.5, "fee_rate": 0.01}]
        result = compare_venue_strategies(metrics)
        d = result.to_dict()
        assert "venues" in d
        assert "best_venue" in d


class TestKalshiEdgeBundleType:
    def test_kalshi_edge_in_bundle_type(self):
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        assert BundleType.KALSHI_EDGE.value == "kalshi_edge"
        assert "edge_summary.json" in REQUIRED_FILES[BundleType.KALSHI_EDGE]
