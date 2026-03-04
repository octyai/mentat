# Tests for multi-leader portfolio allocation.

from __future__ import annotations

import json

import numpy as np
import pytest

from mentat.polymarket.portfolio import (
    PortfolioAllocation,
    PortfolioConstraints,
    build_portfolio_bundle,
    check_rebalance,
    compute_leader_correlation_matrix,
    optimize_portfolio,
    shrinkage_covariance,
    _filter_leaders,
)


# ──── Helpers ────

def _make_cache(n_leaders: int, seed: int = 42) -> dict[str, dict]:
    """Create a synthetic polymarket cache with n leaders."""
    rng = np.random.RandomState(seed)
    families = ["directional", "breakout", "mean_reversion", "barrier_range"]
    cache = {}
    for i in range(n_leaders):
        addr = f"0x{i:040x}"
        score = 50 + rng.uniform(0, 40)
        mean_edge = rng.uniform(-0.02, 0.05)
        n_trades = int(rng.uniform(10, 100))
        cache[addr] = {
            "edge_summary": {
                "n_trades": n_trades,
                "mean_edge": round(mean_edge, 6),
                "std_edge": round(rng.uniform(0.005, 0.03), 6),
                "favorable_pct": round(50 + mean_edge * 500, 2),
                "median_edge": round(mean_edge * 0.9, 6),
            },
            "leader_quality": {
                "score": round(score, 1),
                "grade": "B" if score >= 65 else "C",
                "recommendation": "copy" if score >= 50 else "monitor",
            },
            "leader_classification": {
                "primary_family": families[i % len(families)],
                "primary_confidence": round(rng.uniform(0.4, 0.9), 2),
                "scores": {f: round(rng.uniform(0.1, 0.4), 2) for f in families},
            },
        }
    return cache


# ──── Correlation matrix ────

def test_correlation_matrix_single_leader():
    cache = _make_cache(1)
    corr, addrs = compute_leader_correlation_matrix(cache)
    assert corr.shape == (1, 1)
    assert corr[0, 0] == pytest.approx(1.0)
    assert len(addrs) == 1


def test_correlation_matrix_two_leaders():
    cache = _make_cache(2)
    corr, addrs = compute_leader_correlation_matrix(cache)
    assert corr.shape == (2, 2)
    assert corr[0, 0] == pytest.approx(1.0)
    assert corr[1, 1] == pytest.approx(1.0)
    assert -1.0 <= corr[0, 1] <= 1.0


def test_correlation_matrix_addresses_sorted():
    cache = _make_cache(5)
    _, addrs = compute_leader_correlation_matrix(cache)
    assert addrs == sorted(addrs)


def test_correlation_matrix_diagonal_ones():
    cache = _make_cache(4)
    corr, _ = compute_leader_correlation_matrix(cache)
    for i in range(4):
        assert corr[i, i] == pytest.approx(1.0)


def test_correlation_matrix_symmetric():
    cache = _make_cache(3)
    corr, _ = compute_leader_correlation_matrix(cache)
    np.testing.assert_array_almost_equal(corr, corr.T)


# ──── Shrinkage covariance ────

def test_shrinkage_covariance_shape():
    rng = np.random.RandomState(42)
    returns = rng.normal(0, 0.01, (50, 3))
    cov = shrinkage_covariance(returns)
    assert cov.shape == (3, 3)


def test_shrinkage_covariance_positive_diagonal():
    rng = np.random.RandomState(42)
    returns = rng.normal(0, 0.01, (50, 4))
    cov = shrinkage_covariance(returns)
    for i in range(4):
        assert cov[i, i] > 0


def test_shrinkage_covariance_symmetric():
    rng = np.random.RandomState(42)
    returns = rng.normal(0, 0.01, (50, 3))
    cov = shrinkage_covariance(returns)
    np.testing.assert_array_almost_equal(cov, cov.T)


# ──── Filter leaders ────

def test_filter_leaders_quality_threshold():
    cache = _make_cache(5, seed=100)
    constraints = PortfolioConstraints(min_quality=90, min_trades_per_leader=0)
    included, excluded = _filter_leaders(cache, constraints)
    for addr in included:
        assert cache[addr]["leader_quality"]["score"] >= 90
    for addr in excluded:
        score = cache[addr]["leader_quality"]["score"]
        n_trades = cache[addr]["edge_summary"]["n_trades"]
        assert score < 90 or n_trades < 0


def test_filter_leaders_trade_count():
    cache = _make_cache(5, seed=101)
    constraints = PortfolioConstraints(min_quality=0, min_trades_per_leader=200)
    included, excluded = _filter_leaders(cache, constraints)
    # All leaders have <200 trades in our synthetic cache
    assert len(excluded) == 5


def test_filter_leaders_all_pass():
    cache = _make_cache(3, seed=42)
    constraints = PortfolioConstraints(min_quality=0, min_trades_per_leader=0)
    included, excluded = _filter_leaders(cache, constraints)
    assert len(included) == 3
    assert len(excluded) == 0


# ──── Optimizer ────

def test_optimize_empty():
    alloc = optimize_portfolio({}, np.eye(0), [], {}, PortfolioConstraints())
    assert alloc.weights == {}
    assert alloc.method == "equal_weight"


def test_optimize_equal_weight_fallback():
    """With fewer than min_leaders, should use equal-weight."""
    addrs = ["a", "b", "c"]
    edges = {"a": 0.02, "b": 0.01, "c": 0.03}
    cov = np.eye(3) * 0.01
    families = {"a": "directional", "b": "breakout", "c": "mean_reversion"}
    constraints = PortfolioConstraints(min_leaders=5)

    alloc = optimize_portfolio(edges, cov, addrs, families, constraints)
    assert alloc.method == "equal_weight"
    assert sum(alloc.weights.values()) == pytest.approx(1.0, abs=1e-4)


def test_optimize_weights_sum_to_one():
    """With enough leaders, optimization should produce weights summing to 1."""
    n = 6
    addrs = [f"addr_{i}" for i in range(n)]
    edges = {a: 0.02 + i * 0.005 for i, a in enumerate(addrs)}
    cov = np.eye(n) * 0.01
    families = {a: ["directional", "breakout"][i % 2] for i, a in enumerate(addrs)}
    constraints = PortfolioConstraints(min_leaders=5, max_family_pct=0.80)

    alloc = optimize_portfolio(edges, cov, addrs, families, constraints)
    assert sum(alloc.weights.values()) == pytest.approx(1.0, abs=1e-3)


def test_optimize_nonnegative_weights():
    n = 6
    addrs = [f"addr_{i}" for i in range(n)]
    edges = {a: 0.01 for a in addrs}
    cov = np.eye(n) * 0.01
    families = {a: "directional" for a in addrs}
    constraints = PortfolioConstraints(min_leaders=5, max_family_pct=1.0)

    alloc = optimize_portfolio(edges, cov, addrs, families, constraints)
    for w in alloc.weights.values():
        assert w >= 0.0


# ──── Rebalance ────

def test_rebalance_no_change():
    current = {"a": 0.5, "b": 0.5}
    updated = {"a": 0.5, "b": 0.5}
    assert check_rebalance(current, updated) is False


def test_rebalance_small_shift():
    current = {"a": 0.5, "b": 0.5}
    updated = {"a": 0.55, "b": 0.45}
    assert check_rebalance(current, updated, threshold=0.1) is False


def test_rebalance_large_shift():
    current = {"a": 0.5, "b": 0.5}
    updated = {"a": 0.8, "b": 0.2}
    assert check_rebalance(current, updated, threshold=0.1) is True


# ──── Dataclass ────

def test_portfolio_allocation_to_dict():
    alloc = PortfolioAllocation(
        weights={"a": 0.6, "b": 0.4},
        expected_edge=0.02,
        expected_risk=0.01,
        diversification_ratio=0.8,
        rebalance_needed=False,
        family_exposure={"directional": 0.6, "breakout": 0.4},
        excluded=["c"],
        method="optimized",
    )
    d = alloc.to_dict()
    assert d["weights"] == {"a": 0.6, "b": 0.4}
    assert d["method"] == "optimized"
    assert d["excluded"] == ["c"]


# ──── Integration: bundle ────

def test_build_portfolio_bundle(tmp_path):
    cache = _make_cache(6, seed=42)
    constraints = PortfolioConstraints(min_quality=0, min_trades_per_leader=0, min_leaders=3)
    output_dir = tmp_path / "portfolio_bundle"

    alloc = build_portfolio_bundle(cache, constraints, output_dir)

    # Check files exist
    assert (output_dir / "portfolio_weights.json").is_file()
    assert (output_dir / "leader_summary.json").is_file()
    assert (output_dir / "report.md").is_file()
    assert (output_dir / "bundle.json").is_file()

    # Validate portfolio_weights.json
    weights_data = json.loads((output_dir / "portfolio_weights.json").read_text())
    assert "weights" in weights_data
    assert sum(weights_data["weights"].values()) == pytest.approx(1.0, abs=1e-3)

    # Validate report
    report = (output_dir / "report.md").read_text()
    assert "## Weights" in report
    assert "## Family Exposure" in report
