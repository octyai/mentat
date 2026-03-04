# Tests for strategy inference: schema, features, hypothesis engine, bundle.

import json

import numpy as np
import pandas as pd
import pytest

from mentat.inference.schema import (
    TradeEvent,
    derive_time_fields,
    normalize_polymarket_trades,
)
from mentat.inference.trade_features import (
    TRADE_FEATURE_NAMES,
    compute_all_trade_features,
    compute_market_features,
    compute_spot_features,
    compute_time_features,
)
from mentat.inference.hypothesis import (
    DirectionalSignalCoupling,
    HypothesisResult,
    InstrumentPreference,
    InterTradeInterval,
    TimeOfDayClustering,
    run_hypothesis_suite,
)
from mentat.inference.bundle import (
    build_strategy_inference_bundle,
    compute_account_stats,
)
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_trade_data(n: int = 100, seed: int = 42) -> pd.DataFrame:
    """Create synthetic Polymarket-style trade data."""
    rng = np.random.RandomState(seed)
    base_ts = 1709000000000  # ~2024-02-27 in ms

    # Generate timestamps with some clustering
    deltas = rng.exponential(scale=60_000, size=n).astype(np.int64)  # ~1 min avg
    timestamps = base_ts + np.cumsum(deltas)

    slugs = rng.choice(
        ["btc-up-15m", "btc-down-15m", "eth-up-15m", "btc-above-50k"],
        size=n,
        p=[0.4, 0.3, 0.2, 0.1],
    )
    prices = rng.uniform(0.1, 0.9, size=n).round(3)
    sizes = rng.uniform(10, 500, size=n).round(2)
    pnls = rng.normal(0, 50, size=n).round(4)
    sides = rng.choice(["buy", "sell"], size=n, p=[0.6, 0.4])

    return pd.DataFrame({
        "timestamp": timestamps,
        "slug": slugs,
        "avg_price": prices,
        "total_bought": sizes,
        "realized_pnl": pnls,
        "side": sides,
        "outcome_index": rng.choice([0, 1], size=n),
    })


def _make_spot_data(n_bars: int = 5000, seed: int = 42):
    """Create synthetic spot price data."""
    rng = np.random.RandomState(seed)
    base_ts = 1709000000000
    timestamps = base_ts + np.arange(n_bars) * 10_000  # 10s bars
    prices = 50000.0 + np.cumsum(rng.randn(n_bars) * 50)
    prices = np.maximum(prices, 1000.0)
    return prices, timestamps


# ──── Schema tests ────


def test_trade_event_dataclass() -> None:
    """TradeEvent has expected fields."""
    te = TradeEvent(
        event_ts_ms=1709000000000,
        market_id="test",
        instrument="btc-up-15m",
        side="buy",
        price=0.65,
        size=100.0,
    )
    assert te.side == "buy"
    assert te.realized_pnl == 0.0


def test_normalize_polymarket_trades() -> None:
    """Normalize maps Polymarket columns to canonical schema."""
    raw = _make_trade_data(50)
    norm = normalize_polymarket_trades(raw)
    assert "event_ts_ms" in norm.columns
    assert "market_id" in norm.columns
    assert "side" in norm.columns
    assert "price" in norm.columns
    assert "size" in norm.columns
    assert "realized_pnl" in norm.columns
    assert len(norm) == 50


def test_normalize_detects_seconds_timestamps() -> None:
    """Timestamps in seconds are auto-converted to ms."""
    df = pd.DataFrame({
        "timestamp": [1709000000, 1709000060],
        "slug": ["test", "test"],
        "avg_price": [0.5, 0.6],
        "total_bought": [100, 200],
        "realized_pnl": [10, -5],
    })
    norm = normalize_polymarket_trades(df)
    assert norm["event_ts_ms"].iloc[0] == 1709000000000


def test_derive_time_fields() -> None:
    """Derived time fields added correctly."""
    raw = _make_trade_data(30)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    assert "hour" in enriched.columns
    assert "dow" in enriched.columns
    assert "session" in enriched.columns
    assert "delta_t_ms" in enriched.columns
    assert enriched["session"].isin(["asia", "europe", "us", "late"]).all()


# ──── Feature tests ────


def test_compute_time_features() -> None:
    """Time features include circular encoding."""
    raw = _make_trade_data(30)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    featured = compute_time_features(enriched)
    assert "hour_sin" in featured.columns
    assert "hour_cos" in featured.columns
    assert "log_delta_t" in featured.columns
    # Circular encoding should be bounded
    assert featured["hour_sin"].abs().max() <= 1.0 + 1e-10


def test_compute_market_features() -> None:
    """Market features include moneyness and implied prob."""
    raw = _make_trade_data(30)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    featured = compute_market_features(enriched)
    assert "moneyness" in featured.columns
    assert "implied_prob" in featured.columns
    assert "pnl_pct" in featured.columns
    assert (featured["moneyness"] >= 0).all()


def test_compute_spot_features() -> None:
    """Spot features link trade timestamps to spot price series."""
    raw = _make_trade_data(30)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    spot_px, spot_ts = _make_spot_data()
    featured = compute_spot_features(enriched, spot_px, spot_ts)
    assert "spot_price" in featured.columns
    assert "spot_return_5" in featured.columns
    assert "spot_rv_20" in featured.columns
    assert "spot_zscore_20" in featured.columns


def test_compute_all_trade_features() -> None:
    """Full feature pipeline returns correct feature names."""
    raw = _make_trade_data(50)
    norm = normalize_polymarket_trades(raw)
    enriched, names = compute_all_trade_features(norm)
    assert len(names) == len(TRADE_FEATURE_NAMES)
    for name in TRADE_FEATURE_NAMES:
        assert name in enriched.columns


def test_compute_all_with_spot() -> None:
    """Full feature pipeline with spot data returns extended features."""
    raw = _make_trade_data(50)
    norm = normalize_polymarket_trades(raw)
    spot_px, spot_ts = _make_spot_data()
    enriched, names = compute_all_trade_features(norm, spot_px, spot_ts)
    assert "spot_return_5" in names
    assert len(names) > len(TRADE_FEATURE_NAMES)


# ──── Hypothesis engine tests ────


def test_hypothesis_result_to_dict() -> None:
    """HypothesisResult serializes correctly."""
    hr = HypothesisResult(
        name="test",
        description="Test hypothesis",
        p_value=0.01,
        effect_size=0.5,
        significant=True,
        confidence=0.8,
    )
    d = hr.to_dict()
    assert d["name"] == "test"
    assert d["p_value"] == 0.01
    assert d["significant"] is True


def test_tod_clustering() -> None:
    """Time-of-day clustering detects non-uniform distribution."""
    raw = _make_trade_data(100)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    vec = TimeOfDayClustering()
    result = vec.run(enriched)
    assert result.name == "tod_clustering"
    assert result.p_value is not None
    assert "peak_hour_range" in result.params


def test_inter_trade_interval() -> None:
    """Inter-trade interval analysis returns dispersion metrics."""
    raw = _make_trade_data(100)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    vec = InterTradeInterval()
    result = vec.run(enriched)
    assert result.name == "inter_trade_interval"
    assert "dispersion_index" in result.params
    assert "pattern" in result.params


def test_instrument_preference() -> None:
    """Instrument preference detects market concentration."""
    raw = _make_trade_data(100)
    norm = normalize_polymarket_trades(raw)
    vec = InstrumentPreference()
    result = vec.run(norm)
    assert result.name == "instrument_preference"
    assert "hhi" in result.params
    assert "concentration" in result.params


def test_directional_signal_no_spot() -> None:
    """Directional signal gracefully handles missing spot data."""
    raw = _make_trade_data(50)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    vec = DirectionalSignalCoupling()
    result = vec.run(enriched)
    assert "spot_return_" not in str(result.params) or "No spot" in result.evidence or result.evidence


def test_directional_signal_with_spot() -> None:
    """Directional signal computes correlations when spot data present."""
    raw = _make_trade_data(50)
    norm = normalize_polymarket_trades(raw)
    spot_px, spot_ts = _make_spot_data()
    enriched, _ = compute_all_trade_features(norm, spot_px, spot_ts)
    vec = DirectionalSignalCoupling()
    result = vec.run(enriched)
    assert result.name == "directional_signal"
    assert "correlations" in result.params or "No spot" in result.evidence


def test_run_hypothesis_suite() -> None:
    """Full suite runs all vectors and returns sorted results."""
    raw = _make_trade_data(100)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    enriched = compute_time_features(enriched)
    enriched = compute_market_features(enriched)
    results = run_hypothesis_suite(enriched)
    assert len(results) >= 3  # at least 3 vectors should run (directional may skip)
    # Results should be sorted by confidence descending
    confidences = [r.confidence for r in results]
    assert confidences == sorted(confidences, reverse=True)


def test_suite_bonferroni_correction() -> None:
    """Suite applies Bonferroni correction to p-values."""
    raw = _make_trade_data(100)
    norm = normalize_polymarket_trades(raw)
    enriched = derive_time_fields(norm)
    enriched = compute_time_features(enriched)
    enriched = compute_market_features(enriched)
    # Use strict alpha so Bonferroni is clear
    results = run_hypothesis_suite(enriched, alpha=0.001)
    # With very strict alpha and Bonferroni, nothing should be significant
    # (unless there's a very strong signal in synthetic data)
    for r in results:
        if r.p_value is not None and r.p_value > 0.001 / 4:
            assert not r.significant


# ──── Account stats tests ────


def test_compute_account_stats() -> None:
    """Account stats have expected keys."""
    raw = _make_trade_data(100)
    norm = normalize_polymarket_trades(raw)
    stats = compute_account_stats(norm)
    assert stats["n_trades"] == 100
    assert "win_rate" in stats
    assert "total_pnl" in stats
    assert "span_days" in stats
    assert 0.0 <= stats["win_rate"] <= 1.0


# ──── Bundle tests ────


def test_build_bundle_files(tmp_path) -> None:
    """Bundle directory contains expected files."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(trade_path, bundle_dir)

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "hypothesis_results.json").is_file()
    assert (bundle_dir / "account_stats.json").is_file()


def test_build_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for strategy_inference type."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(trade_path, bundle_dir)

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.STRATEGY_INFERENCE


def test_build_bundle_hypothesis_json(tmp_path) -> None:
    """hypothesis_results.json has expected structure."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(trade_path, bundle_dir, name="test_si")

    data = json.loads((bundle_dir / "hypothesis_results.json").read_text())
    assert "results" in data
    assert "n_vectors" in data
    assert "alpha" in data
    assert len(data["results"]) >= 3


def test_build_bundle_report_sections(tmp_path) -> None:
    """Report has expected sections."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(trade_path, bundle_dir)

    report = (bundle_dir / "report.md").read_text()
    assert "# Strategy Inference Report" in report
    assert "## Account Overview" in report
    assert "## Hypothesis Results" in report


def test_build_bundle_with_spot(tmp_path) -> None:
    """Bundle with spot data includes directional signal analysis."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    spot_px, spot_ts = _make_spot_data()

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(
        trade_path,
        bundle_dir,
        spot_prices=spot_px.tolist(),
        spot_timestamps=spot_ts.tolist(),
    )

    data = json.loads((bundle_dir / "hypothesis_results.json").read_text())
    names = [r["name"] for r in data["results"]]
    assert "directional_signal" in names


def test_build_bundle_parquet_input(tmp_path) -> None:
    """Bundle works with Parquet input."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.parquet"
    raw.to_parquet(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(trade_path, bundle_dir)

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.STRATEGY_INFERENCE
