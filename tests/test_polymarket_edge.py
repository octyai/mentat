# Tests for Polymarket probability modeling + edge estimation (PRDM1).

import json
import math

import numpy as np
import pandas as pd
import pytest

from mentat.polymarket.fair_value import (
    MarketMeta,
    compute_fair_probabilities,
    estimate_realized_vol,
    load_market_meta,
    lognormal_fair_prob,
)
from mentat.polymarket.edge import compute_edge, compute_trade_edges, edge_summary
from mentat.polymarket.features import POLYMARKET_FEATURE_NAMES, compute_polymarket_features
from mentat.polymarket.bundle import build_polymarket_bundle
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_trade_data(n: int = 200, seed: int = 42) -> pd.DataFrame:
    """Create synthetic trade data with some signal."""
    rng = np.random.RandomState(seed)
    base_ts = 1709000000000
    deltas = rng.exponential(scale=60_000, size=n).astype(np.int64)
    timestamps = base_ts + np.cumsum(deltas)

    slugs = rng.choice(
        ["btc-up-15m", "btc-down-15m", "eth-up-15m", "btc-above-50k"],
        size=n, p=[0.4, 0.3, 0.2, 0.1],
    )
    prices = rng.uniform(0.1, 0.9, size=n).round(3)
    sizes = rng.uniform(10, 500, size=n).round(2)
    win_prob = 0.3 + 0.4 * prices
    wins = rng.random(n) < win_prob
    pnls = np.where(wins, rng.uniform(10, 100, n), rng.uniform(-100, -10, n)).round(4)
    sides = rng.choice(["buy", "sell"], size=n, p=[0.6, 0.4])

    return pd.DataFrame({
        "timestamp": timestamps,
        "slug": slugs,
        "avg_price": prices,
        "total_bought": sizes,
        "realized_pnl": pnls,
        "side": sides,
    })


def _make_spot_data(n: int = 500, seed: int = 42):
    """Create synthetic spot price data."""
    rng = np.random.RandomState(seed)
    base_ts = 1708999000000
    timestamps = base_ts + np.arange(n) * 30_000  # 30s bars
    # Random walk around 50k
    log_returns = rng.normal(0, 0.001, size=n)
    prices = 50_000 * np.exp(np.cumsum(log_returns))
    return prices, timestamps


# ──── MarketMeta tests ────


def test_market_meta_round_trip() -> None:
    """MarketMeta serializes and deserializes correctly."""
    meta = MarketMeta(strike=50_000, expiry_ts_ms=1709010000000, fee_rate=0.015)
    d = meta.to_dict()
    restored = MarketMeta.from_dict(d)
    assert restored.strike == 50_000
    assert restored.expiry_ts_ms == 1709010000000
    assert restored.fee_rate == 0.015


def test_load_market_meta_from_dict() -> None:
    """load_market_meta accepts a dict."""
    meta = load_market_meta({"strike": 60_000, "expiry_ts_ms": 1709020000000})
    assert meta.strike == 60_000
    assert meta.settlement_rule == "above"


def test_load_market_meta_from_file(tmp_path) -> None:
    """load_market_meta reads from JSON file."""
    path = tmp_path / "meta.json"
    path.write_text(json.dumps({"strike": 45_000, "expiry_ts_ms": 1709030000000, "fee_rate": 0.01}))
    meta = load_market_meta(path)
    assert meta.strike == 45_000
    assert meta.fee_rate == 0.01


# ──── Fair value math tests ────


def test_lognormal_fair_prob_at_money() -> None:
    """At-the-money with reasonable vol should be near 0.5."""
    p = lognormal_fair_prob(spot=50_000, strike=50_000, tau_years=1/365, sigma=0.5)
    assert 0.3 < p < 0.7


def test_lognormal_fair_prob_deep_itm() -> None:
    """Spot well above strike → probability near 1."""
    p = lognormal_fair_prob(spot=60_000, strike=40_000, tau_years=1/365, sigma=0.5)
    assert p > 0.9


def test_lognormal_fair_prob_deep_otm() -> None:
    """Spot well below strike → probability near 0."""
    p = lognormal_fair_prob(spot=40_000, strike=60_000, tau_years=1/365, sigma=0.5)
    assert p < 0.1


def test_lognormal_fair_prob_at_expiry() -> None:
    """At expiry, result is deterministic."""
    assert lognormal_fair_prob(spot=55_000, strike=50_000, tau_years=0, sigma=0.5) == 1.0
    assert lognormal_fair_prob(spot=45_000, strike=50_000, tau_years=0, sigma=0.5) == 0.0


def test_lognormal_fair_prob_higher_vol_widens() -> None:
    """Higher vol should make OTM prob higher (more uncertainty)."""
    p_low = lognormal_fair_prob(spot=48_000, strike=52_000, tau_years=1/365, sigma=0.3)
    p_high = lognormal_fair_prob(spot=48_000, strike=52_000, tau_years=1/365, sigma=0.8)
    assert p_high > p_low


def test_estimate_realized_vol() -> None:
    """Realized vol is positive and finite."""
    prices, _ = _make_spot_data(100)
    rv = estimate_realized_vol(prices, window=20)
    assert rv.shape == (100,)
    # First value may be NaN, rest should be positive
    valid = rv[~np.isnan(rv)]
    assert len(valid) > 0
    assert np.all(valid >= 0)
    assert np.all(np.isfinite(valid))


# ──── Edge computation tests ────


def test_compute_edge_buy_positive() -> None:
    """Buying when fair > market+fee → positive edge."""
    edge = compute_edge(fair_prob=0.7, market_price=0.5, side="buy", fee_rate=0.02)
    assert edge > 0  # 0.7 - 0.52 = 0.18


def test_compute_edge_buy_negative() -> None:
    """Buying when fair < market+fee → negative edge."""
    edge = compute_edge(fair_prob=0.4, market_price=0.5, side="buy", fee_rate=0.02)
    assert edge < 0  # 0.4 - 0.52 = -0.12


def test_compute_edge_sell_positive() -> None:
    """Selling when market-fee > fair → positive edge."""
    edge = compute_edge(fair_prob=0.3, market_price=0.5, side="sell", fee_rate=0.02)
    assert edge > 0  # 0.48 - 0.3 = 0.18


def test_compute_edge_symmetry() -> None:
    """Edge is symmetric around fair value (modulo fees)."""
    edge_buy = compute_edge(fair_prob=0.5, market_price=0.4, side="buy", fee_rate=0.0)
    edge_sell = compute_edge(fair_prob=0.5, market_price=0.6, side="sell", fee_rate=0.0)
    assert abs(edge_buy - edge_sell) < 1e-10


# ──── Feature engineering tests ────


def test_polymarket_features_shape() -> None:
    """compute_polymarket_features returns correct feature set."""
    trades = _make_trade_data(100)
    spot_px, spot_ts = _make_spot_data(300)
    meta = MarketMeta(strike=50_000, expiry_ts_ms=1709100000000)
    enriched, features = compute_polymarket_features(trades, meta, spot_px, spot_ts)
    assert len(enriched) == 100
    for feat in POLYMARKET_FEATURE_NAMES:
        assert feat in enriched.columns, f"missing feature: {feat}"
    assert "fair_prob" in features
    assert "edge" in features
    # pnl_pct should be excluded (leaky)
    assert "pnl_pct" not in features


def test_polymarket_features_fair_prob_range() -> None:
    """Fair probabilities are in [0, 1]."""
    trades = _make_trade_data(100)
    spot_px, spot_ts = _make_spot_data(300)
    meta = MarketMeta(strike=50_000, expiry_ts_ms=1709100000000)
    enriched, _ = compute_polymarket_features(trades, meta, spot_px, spot_ts)
    assert enriched["fair_prob"].min() >= 0.0
    assert enriched["fair_prob"].max() <= 1.0


# ──── Bundle tests ────


def test_build_polymarket_bundle_files(tmp_path) -> None:
    """Polymarket edge bundle contains expected files."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
        strike=50_000,
        expiry_ts_ms=1709100000000,
    )

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "edge_summary.json").is_file()
    assert (bundle_dir / "fair_prob_stats.json").is_file()
    assert (bundle_dir / "market_meta.json").is_file()
    assert (bundle_dir / "account_stats.json").is_file()
    assert (bundle_dir / "hypothesis_results.json").is_file()
    assert (bundle_dir / "feature_contract.json").is_file()


def test_build_polymarket_bundle_validates(tmp_path) -> None:
    """Polymarket edge bundle passes validate_bundle."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
        strike=50_000,
        expiry_ts_ms=1709100000000,
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.POLYMARKET_EDGE


def test_build_polymarket_bundle_edge_summary_structure(tmp_path) -> None:
    """edge_summary.json has expected fields."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
        strike=50_000,
        expiry_ts_ms=1709100000000,
    )

    data = json.loads((bundle_dir / "edge_summary.json").read_text())
    assert "n_trades" in data
    assert "n_favorable" in data
    assert "mean_edge" in data
    assert "net_edge" in data
    assert "edge_per_dollar" in data


def test_build_polymarket_bundle_report_sections(tmp_path) -> None:
    """Report has all expected sections."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
        strike=50_000,
        expiry_ts_ms=1709100000000,
    )

    report = (bundle_dir / "report.md").read_text()
    assert "# Polymarket Edge Report" in report
    assert "## Market Metadata" in report
    assert "## Fair Probability Model" in report
    assert "## Edge Summary" in report
    assert "## Feature Contract" in report


def test_build_polymarket_bundle_parquet_input(tmp_path) -> None:
    """Bundle works with Parquet input."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.parquet"
    raw.to_parquet(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data(500)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
        strike=50_000,
        expiry_ts_ms=1709100000000,
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.POLYMARKET_EDGE


def test_build_polymarket_bundle_below_settlement(tmp_path) -> None:
    """Bundle works with 'below' settlement rule."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data(300)

    bundle_dir = tmp_path / "bundle"
    build_polymarket_bundle(
        trade_path, bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
        strike=50_000,
        expiry_ts_ms=1709100000000,
        settlement_rule="below",
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.POLYMARKET_EDGE


class TestBundleONNXInclusion:
    """T4: Leader ONNX included in bundle when available."""

    def test_bundle_without_onnx(self, tmp_path):
        """Bundle works fine without leader ONNX model."""
        # This is covered by existing bundle tests — just verify no crash
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        assert "leader_model.onnx" not in REQUIRED_FILES.get(BundleType.POLYMARKET_EDGE, [])

    def test_onnx_optional_in_schema(self):
        """leader_model.onnx is NOT in REQUIRED_FILES — it's optional."""
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        required = REQUIRED_FILES[BundleType.POLYMARKET_EDGE]
        assert "leader_model.onnx" not in required
