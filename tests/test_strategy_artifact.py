# Tests for strategy artifact builder (PRDM3).

import json

import numpy as np
import pandas as pd
import pytest

from mentat.inference.artifact import (
    StrategySpec,
    build_strategy_artifact_bundle,
    build_strategy_spec,
    generate_artifact_report,
)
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


# ──── StrategySpec tests ────


def test_strategy_spec_defaults() -> None:
    """StrategySpec has sensible defaults."""
    spec = StrategySpec(name="test")
    assert spec.version == "1.0.0"
    assert spec.position_fraction == 0.05
    assert spec.max_daily_loss_pct == 5.0
    assert spec.max_concurrent_positions == 3


def test_strategy_spec_to_dict() -> None:
    """StrategySpec serializes with all sections."""
    spec = StrategySpec(
        name="test_strat",
        rules=[{"condition": "x > 0", "confidence": 0.8, "lift": 1.5}],
        feature_names=["x", "y"],
        oos_sharpe=1.5,
        placebo_significant=True,
    )
    d = spec.to_dict()
    assert d["name"] == "test_strat"
    assert "feature_contract" in d
    assert "thresholds" in d
    assert "sizing" in d
    assert "risk_limits" in d
    assert "validation" in d
    assert "provenance" in d
    assert d["validation"]["oos_sharpe"] == 1.5
    assert d["validation"]["placebo_significant"] is True


def test_build_strategy_spec() -> None:
    """build_strategy_spec extracts rules and validation metrics."""
    candidates = [
        {
            "name": "rule_1",
            "rules": [
                {"condition": "a > 0.5", "confidence": 0.75, "lift": 1.5, "prediction": "win"},
                {"condition": "b < 0.3", "confidence": 0.65, "lift": 1.3, "prediction": "win"},
            ],
            "feature_names": ["a", "b", "c"],
        },
    ]
    validation = {
        "walk_forward": {"oos_sharpe": 1.2, "oos_accuracy": 0.6},
        "placebo": {"significant": True},
        "latency_sensitivity": {"sensitivity": "low (robust to delay)"},
    }
    spec = build_strategy_spec(candidates, validation, name="test")
    assert spec.name == "test"
    assert len(spec.rules) == 2
    assert spec.oos_sharpe == 1.2
    assert spec.placebo_significant is True
    assert spec.latency_sensitivity == "low (robust to delay)"


def test_build_strategy_spec_filters_by_confidence() -> None:
    """Rules below min_confidence are excluded."""
    candidates = [
        {
            "name": "r1",
            "rules": [
                {"condition": "a > 0", "confidence": 0.9, "lift": 2.0},
                {"condition": "b > 0", "confidence": 0.3, "lift": 0.5},
            ],
            "feature_names": ["a", "b"],
        },
    ]
    spec = build_strategy_spec(candidates, None, min_confidence=0.6)
    assert len(spec.rules) == 1
    assert spec.rules[0]["condition"] == "a > 0"


def test_generate_artifact_report() -> None:
    """Report contains all expected sections."""
    spec = StrategySpec(
        name="test",
        rules=[{"condition": "x > 0", "confidence": 0.8, "lift": 1.5}],
        feature_names=["x", "y"],
        oos_sharpe=1.5,
    )
    report = generate_artifact_report(spec)
    assert "# Strategy Artifact Report" in report
    assert "## Decision Rules" in report
    assert "## Thresholds" in report
    assert "## Sizing" in report
    assert "## Risk Limits" in report
    assert "## Validation Summary" in report
    assert "## Feature Contract" in report


# ──── Full bundle tests ────


def test_build_artifact_bundle_files(tmp_path) -> None:
    """Artifact bundle contains expected files."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_artifact_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=20, max_delay_steps=3,
    )

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "strategy_spec.json").is_file()
    assert (bundle_dir / "account_stats.json").is_file()
    assert (bundle_dir / "hypothesis_results.json").is_file()
    assert (bundle_dir / "validation.json").is_file()


def test_build_artifact_bundle_validates(tmp_path) -> None:
    """Artifact bundle passes validate_bundle."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_artifact_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=20, max_delay_steps=3,
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.STRATEGY_ARTIFACT


def test_artifact_spec_json_structure(tmp_path) -> None:
    """strategy_spec.json has expected structure."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_artifact_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=10, max_delay_steps=3,
    )

    data = json.loads((bundle_dir / "strategy_spec.json").read_text())
    assert "name" in data
    assert "rules" in data
    assert "feature_contract" in data
    assert "thresholds" in data
    assert "sizing" in data
    assert "risk_limits" in data
    assert "validation" in data
    assert "provenance" in data


def test_artifact_report_sections(tmp_path) -> None:
    """Report has all artifact-specific sections."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_artifact_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=10, max_delay_steps=3,
    )

    report = (bundle_dir / "report.md").read_text()
    assert "# Strategy Artifact Report" in report
    assert "## Decision Rules" in report
    assert "## Risk Limits" in report


def test_artifact_parquet_input(tmp_path) -> None:
    """Artifact bundle works with Parquet input."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.parquet"
    raw.to_parquet(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_artifact_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=10, max_delay_steps=3,
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.STRATEGY_ARTIFACT
