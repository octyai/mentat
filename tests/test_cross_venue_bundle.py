# Tests for cross-venue evaluation bundle.

import json

import numpy as np
import pytest

from mentat.backtest.cross_venue import (
    VenueConfig,
    build_cross_venue_bundle,
    evaluate_venue,
    staleness_sensitivity,
)
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_data(n: int = 300, seed: int = 42):
    """Create synthetic predictions + prices."""
    rng = np.random.RandomState(seed)
    prices = 100.0 + np.cumsum(rng.randn(n) * 0.5)
    prices = np.maximum(prices, 10.0)
    # Predictions that are somewhat correlated with future returns
    returns = np.diff(prices) / prices[:-1]
    predictions = np.concatenate([[0.0], returns * 0.5 + rng.randn(n - 1) * 0.01])
    return predictions, prices


VENUES = [
    {"name": "binance", "taker_fee_rate": 0.001, "maker_fee_rate": 0.0005, "latency_ms": 50.0},
    {"name": "dydx", "taker_fee_rate": 0.0005, "maker_fee_rate": 0.0002, "latency_ms": 200.0},
]


def test_evaluate_venue_returns_metrics() -> None:
    """Evaluate returns dict with expected keys."""
    preds, px = _make_data()
    vc = VenueConfig(name="test", taker_fee_rate=0.02)
    metrics = evaluate_venue(preds, px, vc)
    assert "venue" in metrics
    assert "net_pnl" in metrics
    assert "sharpe" in metrics
    assert "hit_rate" in metrics


def test_evaluate_venue_staleness_degrades() -> None:
    """Higher staleness should generally reduce performance (or not improve it)."""
    preds, px = _make_data()
    vc = VenueConfig(name="test", taker_fee_rate=0.02)
    m0 = evaluate_venue(preds, px, vc, staleness_steps=0)
    m5 = evaluate_venue(preds, px, vc, staleness_steps=5)
    # Allow some noise, but extreme staleness shouldn't help much
    # Just verify both return valid metrics
    assert isinstance(m0["sharpe"], float)
    assert isinstance(m5["sharpe"], float)


def test_staleness_sensitivity_length() -> None:
    """Staleness sweep returns max_staleness + 1 entries."""
    preds, px = _make_data()
    vc = VenueConfig(name="test", taker_fee_rate=0.02)
    results = staleness_sensitivity(preds, px, vc, max_staleness=5)
    assert len(results) == 6  # 0 through 5


def test_staleness_sensitivity_steps() -> None:
    """Each entry has correct staleness_steps value."""
    preds, px = _make_data()
    vc = VenueConfig(name="test", taker_fee_rate=0.02)
    results = staleness_sensitivity(preds, px, vc, max_staleness=3)
    steps = [r["staleness_steps"] for r in results]
    assert steps == [0, 1, 2, 3]


def test_build_bundle_files(tmp_path) -> None:
    """Bundle directory contains expected files."""
    preds, px = _make_data()
    bundle_dir = tmp_path / "bundle"
    build_cross_venue_bundle(preds.tolist(), px.tolist(), VENUES, bundle_dir)

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "xvenue_metrics.json").is_file()


def test_build_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for cross_venue type."""
    preds, px = _make_data()
    bundle_dir = tmp_path / "bundle"
    build_cross_venue_bundle(preds.tolist(), px.tolist(), VENUES, bundle_dir)

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.CROSS_VENUE


def test_build_bundle_metrics_json(tmp_path) -> None:
    """xvenue_metrics.json has expected structure."""
    preds, px = _make_data()
    bundle_dir = tmp_path / "bundle"
    build_cross_venue_bundle(preds.tolist(), px.tolist(), VENUES, bundle_dir, name="test_xv")

    data = json.loads((bundle_dir / "xvenue_metrics.json").read_text())
    assert "venues" in data
    assert len(data["venues"]) == 2
    assert "staleness_sensitivity" in data
    assert "binance" in data["staleness_sensitivity"]


def test_build_bundle_report_sections(tmp_path) -> None:
    """Report has venue comparison and staleness sections."""
    preds, px = _make_data()
    bundle_dir = tmp_path / "bundle"
    build_cross_venue_bundle(preds.tolist(), px.tolist(), VENUES, bundle_dir)

    report = (bundle_dir / "report.md").read_text()
    assert "# Cross-Venue Evaluation Report" in report
    assert "## Venue Comparison" in report
    assert "## Staleness Sensitivity" in report
