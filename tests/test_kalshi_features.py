# Tests for Kalshi features + fair value (Phase 4 Step 2 PRDM1).

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


def _make_kalshi_df(n: int = 50) -> pd.DataFrame:
    np.random.seed(42)
    return pd.DataFrame({
        "event_ts_ms": list(range(1000, 1000 + n)),
        "price": np.random.uniform(0.1, 0.9, n),
        "side": np.random.choice(["buy", "sell"], n),
        "size": np.random.randint(1, 20, n).astype(float),
        "market_id": ["KXBTC"] * n,
        "fee": [0.07] * n,
    })


class TestKalshiFeatures:
    def test_basic_features(self):
        from mentat.kalshi.features import compute_kalshi_features
        df = _make_kalshi_df()
        enriched, names = compute_kalshi_features(df)
        assert len(enriched) == len(df)
        assert "implied_prob" in enriched.columns
        assert "fee_pct_of_price" in enriched.columns
        assert len(names) > 0

    def test_with_market_meta(self):
        from mentat.kalshi import KalshiMarketMeta
        from mentat.kalshi.features import compute_kalshi_features
        meta = KalshiMarketMeta(ticker="TEST", category="crypto", expiry_ts_ms=2000)
        df = _make_kalshi_df(20)
        enriched, names = compute_kalshi_features(df, meta)
        assert "expiry_proximity" in enriched.columns
        assert "category_encoded" in enriched.columns

    def test_empty_dataframe(self):
        from mentat.kalshi.features import compute_kalshi_features
        df = pd.DataFrame(columns=["event_ts_ms", "price", "side", "size", "market_id", "fee"])
        enriched, names = compute_kalshi_features(df)
        assert len(enriched) == 0
        assert len(names) > 0

    def test_feature_names_constant(self):
        from mentat.kalshi.features import KALSHI_FEATURE_NAMES
        assert isinstance(KALSHI_FEATURE_NAMES, list)
        assert len(KALSHI_FEATURE_NAMES) > 5

    def test_fee_pct_high_for_cheap(self):
        from mentat.kalshi.features import compute_kalshi_features
        df = pd.DataFrame({
            "event_ts_ms": [1000, 1001],
            "price": [0.05, 0.95],  # cheap vs expensive
            "side": ["buy", "buy"],
            "size": [1.0, 1.0],
            "market_id": ["X", "X"],
            "fee": [0.07, 0.07],
        })
        enriched, _ = compute_kalshi_features(df)
        # Fee as pct should be higher for cheaper contract
        assert enriched.iloc[0]["fee_pct_of_price"] > enriched.iloc[1]["fee_pct_of_price"]

    def test_settlement_imminence(self):
        from mentat.kalshi import KalshiMarketMeta
        from mentat.kalshi.features import compute_kalshi_features
        meta = KalshiMarketMeta(ticker="T", expiry_ts_ms=1100)
        df = pd.DataFrame({
            "event_ts_ms": [1000, 1050, 1095],
            "price": [0.5, 0.5, 0.5],
            "side": ["buy", "buy", "buy"],
            "size": [1.0, 1.0, 1.0],
            "market_id": ["T"] * 3,
            "fee": [0.07] * 3,
        })
        enriched, _ = compute_kalshi_features(df, meta)
        # Last trade should be near settlement
        assert enriched.iloc[2]["settlement_imminence"] >= enriched.iloc[0]["settlement_imminence"]


class TestKalshiFairValue:
    def test_basic_fair_prob(self):
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob
        # Mid-price with good liquidity should return near market price
        fp = estimate_kalshi_fair_prob(0.5, expiry_proximity=0.5, trade_count=200)
        assert 0.3 < fp < 0.7

    def test_thin_market_shrinks_to_half(self):
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob
        # Very few trades -> shrink toward 0.5
        fp_thin = estimate_kalshi_fair_prob(0.9, trade_count=5)
        fp_thick = estimate_kalshi_fair_prob(0.9, trade_count=500)
        assert fp_thin < fp_thick  # thin market less extreme

    def test_near_expiry_trusts_market(self):
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob
        fp = estimate_kalshi_fair_prob(0.85, expiry_proximity=0.95, trade_count=200)
        assert fp > 0.75  # near expiry: trusts market price

    def test_compute_fair_probabilities(self):
        from mentat.kalshi.fair_value import compute_kalshi_fair_probabilities
        df = _make_kalshi_df(20)
        df["expiry_proximity"] = np.linspace(0, 1, 20)
        result = compute_kalshi_fair_probabilities(df)
        assert "fair_prob" in result.columns
        assert all(0 <= p <= 1 for p in result["fair_prob"])

    def test_empty_df(self):
        from mentat.kalshi.fair_value import compute_kalshi_fair_probabilities
        df = pd.DataFrame(columns=["event_ts_ms", "price", "side", "size"])
        result = compute_kalshi_fair_probabilities(df)
        assert "fair_prob" in result.columns
        assert len(result) == 0


class TestKalshiEdge:
    def test_buy_edge_positive(self):
        from mentat.kalshi.edge import compute_kalshi_edge
        # fair_prob > market_price + fee -> positive edge
        edge = compute_kalshi_edge(fair_prob=0.8, market_price=0.5, side="buy", fee_per_contract=0.07)
        assert edge > 0

    def test_buy_edge_negative(self):
        from mentat.kalshi.edge import compute_kalshi_edge
        # fair_prob < market_price + fee -> negative edge
        edge = compute_kalshi_edge(fair_prob=0.4, market_price=0.5, side="buy", fee_per_contract=0.07)
        assert edge < 0

    def test_sell_edge(self):
        from mentat.kalshi.edge import compute_kalshi_edge
        edge = compute_kalshi_edge(fair_prob=0.3, market_price=0.7, side="sell", fee_per_contract=0.07)
        assert edge > 0  # market_price - fair_prob - fee > 0

    def test_trade_edges_df(self):
        from mentat.kalshi.edge import compute_kalshi_trade_edges
        df = _make_kalshi_df(20)
        df["fair_prob"] = np.random.uniform(0.2, 0.8, 20)
        result = compute_kalshi_trade_edges(df)
        assert "edge" in result.columns
        assert "favorable" in result.columns

    def test_edge_summary(self):
        from mentat.kalshi.edge import compute_kalshi_trade_edges, kalshi_edge_summary
        df = _make_kalshi_df(30)
        df["fair_prob"] = np.random.uniform(0.2, 0.8, 30)
        df = compute_kalshi_trade_edges(df)
        summary = kalshi_edge_summary(df)
        assert "n_trades" in summary
        assert "breakeven_edge" in summary
        assert "fee_model" in summary
        assert summary["fee_model"] == "flat"

    def test_edge_summary_empty(self):
        from mentat.kalshi.edge import kalshi_edge_summary
        df = pd.DataFrame(columns=["edge", "favorable", "price"])
        summary = kalshi_edge_summary(df)
        assert summary["n_trades"] == 0
