# Tests for strategy inference PRDM2: rule induction, candidates, validation.

import json

import numpy as np
import pandas as pd
import pytest

from mentat.inference.schema import normalize_polymarket_trades
from mentat.inference.trade_features import compute_all_trade_features
from mentat.inference.rules import (
    ExtractedRule,
    StrategyCandidate,
    extract_rules_from_trades,
    extract_tree_rules,
    generate_candidates,
)
from mentat.inference.validation import (
    latency_sensitivity,
    placebo_test,
    walk_forward_validate,
)
from mentat.inference.bundle import build_strategy_inference_bundle
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_trade_data(n: int = 200, seed: int = 42) -> pd.DataFrame:
    """Create synthetic Polymarket-style trade data with some signal."""
    rng = np.random.RandomState(seed)
    base_ts = 1709000000000

    deltas = rng.exponential(scale=60_000, size=n).astype(np.int64)
    timestamps = base_ts + np.cumsum(deltas)

    slugs = rng.choice(
        ["btc-up-15m", "btc-down-15m", "eth-up-15m", "btc-above-50k"],
        size=n,
        p=[0.4, 0.3, 0.2, 0.1],
    )
    prices = rng.uniform(0.1, 0.9, size=n).round(3)
    sizes = rng.uniform(10, 500, size=n).round(2)

    # Inject some signal: higher prices → more wins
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


def _enrich(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    norm = normalize_polymarket_trades(df)
    return compute_all_trade_features(norm)


# ──── Rule extraction tests ────


def test_extracted_rule_dataclass() -> None:
    """ExtractedRule has expected fields and serializes."""
    rule = ExtractedRule(
        condition="price > 0.5",
        prediction="win",
        support=50,
        confidence=0.7,
        lift=1.4,
    )
    d = rule.to_dict()
    assert d["condition"] == "price > 0.5"
    assert d["lift"] == 1.4


def test_extract_tree_rules() -> None:
    """Tree rules extracted from synthetic data."""
    rng = np.random.RandomState(42)
    X = rng.randn(100, 3)
    y = (X[:, 0] > 0).astype(int)  # Simple signal
    names = ["f1", "f2", "f3"]
    rules = extract_tree_rules(X, y, names, max_depth=3)
    assert len(rules) > 0
    assert all(isinstance(r, ExtractedRule) for r in rules)
    # Should find rules about f1
    f1_rules = [r for r in rules if "f1" in r.condition]
    assert len(f1_rules) > 0


def test_extract_rules_from_trades() -> None:
    """Rules extracted from enriched trade data."""
    raw = _make_trade_data(200)
    enriched, names = _enrich(raw)
    rules, meta = extract_rules_from_trades(enriched, names)
    assert len(rules) > 0
    assert "n_rules" in meta
    assert "accuracy_train" in meta
    assert meta["n_samples"] == 200


def test_extract_rules_too_few_samples() -> None:
    """Gracefully handles too few samples."""
    raw = _make_trade_data(5)
    enriched, names = _enrich(raw)
    rules, meta = extract_rules_from_trades(enriched, names, min_samples_leaf=10)
    assert rules == []
    assert "error" in meta


def test_strategy_candidate_dataclass() -> None:
    """StrategyCandidate serializes correctly."""
    rule = ExtractedRule("x > 0", "win", 50, 0.8, 1.5)
    cand = StrategyCandidate(
        name="test",
        rules=[rule],
        feature_names=["x"],
        description="Test candidate",
    )
    d = cand.to_dict()
    assert d["name"] == "test"
    assert len(d["rules"]) == 1


def test_generate_candidates() -> None:
    """Candidates generated from rules + hypotheses."""
    rules = [
        ExtractedRule("a > 0", "win", 30, 0.75, 1.5),
        ExtractedRule("b < 1", "win", 25, 0.70, 1.3),
        ExtractedRule("c > 2", "loss", 40, 0.60, 1.1),
    ]
    hypotheses = [
        {"name": "tod_clustering", "significant": True, "confidence": 0.8},
        {"name": "inter_trade", "significant": False, "confidence": 0.3},
    ]
    candidates = generate_candidates(rules, hypotheses, ["a", "b", "c"])
    assert len(candidates) >= 1
    # Composite should exist if we have 2+ win rules
    names = [c.name for c in candidates]
    assert "composite" in names
    # Hypothesis support should include significant ones
    for c in candidates:
        assert "tod_clustering" in c.hypothesis_support


def test_generate_candidates_no_good_rules() -> None:
    """Candidates still generated with low-lift rules."""
    rules = [
        ExtractedRule("a > 0", "win", 30, 0.55, 1.0),
    ]
    candidates = generate_candidates(rules, [], ["a"], min_lift=1.2)
    # Should fall back to all win rules
    assert len(candidates) >= 1


# ──── Walk-forward validation tests ────


def test_walk_forward_validate() -> None:
    """Walk-forward returns per-fold metrics and OOS aggregates."""
    raw = _make_trade_data(200)
    enriched, names = _enrich(raw)
    result = walk_forward_validate(enriched, names, n_folds=3)
    assert "oos_accuracy" in result
    assert "oos_sharpe" in result
    assert "oos_total_pnl" in result
    assert "folds" in result
    assert len(result["folds"]) == 3
    assert 0.0 <= result["oos_accuracy"] <= 1.0


def test_walk_forward_too_few_samples() -> None:
    """Gracefully handles insufficient data."""
    raw = _make_trade_data(10)
    enriched, names = _enrich(raw)
    result = walk_forward_validate(enriched, names, n_folds=5, min_train=30)
    assert "error" in result


def test_walk_forward_fold_structure() -> None:
    """Each fold has expected keys."""
    raw = _make_trade_data(200)
    enriched, names = _enrich(raw)
    result = walk_forward_validate(enriched, names, n_folds=4)
    for fold in result["folds"]:
        assert "fold" in fold
        assert "train_size" in fold
        assert "test_size" in fold
        assert "accuracy" in fold
        assert "n_trades_taken" in fold


# ──── Placebo test tests ────


def test_placebo_test() -> None:
    """Placebo test returns null distribution stats."""
    raw = _make_trade_data(200)
    enriched, names = _enrich(raw)
    result = placebo_test(enriched, names, n_shuffles=50)
    assert "real_accuracy" in result
    assert "placebo_mean" in result
    assert "placebo_p95" in result
    assert "p_value_empirical" in result
    assert "significant" in result
    assert 0.0 <= result["placebo_mean"] <= 1.0


def test_placebo_too_few_samples() -> None:
    """Handles insufficient data."""
    raw = _make_trade_data(10)
    enriched, names = _enrich(raw)
    result = placebo_test(enriched, names)
    assert "error" in result


# ──── Latency sensitivity tests ────


def test_latency_sensitivity() -> None:
    """Latency curve returns delay-performance pairs."""
    raw = _make_trade_data(200)
    enriched, names = _enrich(raw)
    result = latency_sensitivity(enriched, names, max_delay_steps=5)
    assert "curve" in result
    assert "sensitivity" in result
    assert len(result["curve"]) >= 2
    # First entry should be delay=0
    assert result["curve"][0]["delay_steps"] == 0
    # Baseline PnL pct should be 100%
    assert result["curve"][0]["pnl_pct_of_baseline"] == 100.0


def test_latency_sensitivity_decay() -> None:
    """Delay steps are sequential."""
    raw = _make_trade_data(200)
    enriched, names = _enrich(raw)
    result = latency_sensitivity(enriched, names, max_delay_steps=5)
    delays = [pt["delay_steps"] for pt in result["curve"]]
    assert delays == list(range(len(delays)))


# ──── Extended bundle tests ────


def test_bundle_with_rules_and_validation(tmp_path) -> None:
    """Full bundle includes rules, candidates, and validation."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(
        trade_path, bundle_dir,
        run_rules=True,
        run_validation=True,
        n_folds=3,
        n_placebo_shuffles=20,
        max_delay_steps=5,
    )

    assert (bundle_dir / "rules.json").is_file()
    assert (bundle_dir / "candidates.json").is_file()
    assert (bundle_dir / "validation.json").is_file()

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.STRATEGY_INFERENCE


def test_bundle_rules_json_structure(tmp_path) -> None:
    """rules.json has expected structure."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(trade_path, bundle_dir, n_placebo_shuffles=10)

    data = json.loads((bundle_dir / "rules.json").read_text())
    assert "metadata" in data
    assert "rules" in data
    assert len(data["rules"]) > 0
    assert "condition" in data["rules"][0]
    assert "lift" in data["rules"][0]


def test_bundle_validation_json_structure(tmp_path) -> None:
    """validation.json has walk_forward, placebo, latency_sensitivity."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=20, max_delay_steps=3,
    )

    data = json.loads((bundle_dir / "validation.json").read_text())
    assert "walk_forward" in data
    assert "placebo" in data
    assert "latency_sensitivity" in data
    assert "folds" in data["walk_forward"]
    assert "significant" in data["placebo"]
    assert "curve" in data["latency_sensitivity"]


def test_bundle_report_has_prdm2_sections(tmp_path) -> None:
    """Report includes rules, validation, placebo, and latency sections."""
    raw = _make_trade_data(200)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(
        trade_path, bundle_dir,
        n_folds=3, n_placebo_shuffles=20, max_delay_steps=3,
    )

    report = (bundle_dir / "report.md").read_text()
    assert "## Extracted Rules" in report
    assert "## Strategy Candidates" in report
    assert "## Walk-Forward Validation" in report
    assert "## Placebo Test" in report
    assert "## Latency Sensitivity" in report


def test_bundle_without_rules(tmp_path) -> None:
    """Bundle still validates when rules/validation are disabled."""
    raw = _make_trade_data(100)
    trade_path = tmp_path / "trades.csv"
    raw.to_csv(trade_path, index=False)

    bundle_dir = tmp_path / "bundle"
    build_strategy_inference_bundle(
        trade_path, bundle_dir,
        run_rules=False,
        run_validation=False,
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.STRATEGY_INFERENCE
    # Should not have rules/validation files
    assert not (bundle_dir / "rules.json").is_file()
    assert not (bundle_dir / "validation.json").is_file()
