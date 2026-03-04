# Tests for convexity validation bundle: gamma proxy, tail metrics, crisis alpha, bundle builder.

import json

import numpy as np
import pytest

from mentat.backtest.convexity import (
    build_convexity_bundle,
    compute_crisis_alpha,
    compute_gamma_proxy,
    compute_tail_metrics,
    generate_convexity_report,
)
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_returns(n: int = 500, seed: int = 42):
    """Generate synthetic strategy + benchmark returns with positive convexity."""
    rng = np.random.RandomState(seed)
    benchmark = rng.randn(n) * 0.01  # daily benchmark returns ~1% vol
    # Strategy has convexity: benefits more from large moves
    strategy = 0.001 + 0.8 * benchmark + 0.5 * benchmark ** 2 + rng.randn(n) * 0.005
    return strategy, benchmark


# ---- Gamma proxy ----

def test_gamma_proxy_keys() -> None:
    """Returns dict with alpha, beta, gamma, r_squared."""
    s, b = _make_returns()
    result = compute_gamma_proxy(s, b)
    assert "alpha" in result
    assert "beta" in result
    assert "gamma" in result
    assert "r_squared" in result


def test_gamma_proxy_positive_convexity() -> None:
    """Convex strategy has gamma > 0."""
    s, b = _make_returns()
    result = compute_gamma_proxy(s, b)
    assert result["gamma"] > 0


def test_gamma_proxy_r_squared_range() -> None:
    """R-squared is in [0, 1]."""
    s, b = _make_returns()
    result = compute_gamma_proxy(s, b)
    assert 0.0 <= result["r_squared"] <= 1.0


# ---- Tail metrics ----

def test_tail_metrics_all_keys() -> None:
    """Returns all expected metric keys."""
    s, _ = _make_returns()
    result = compute_tail_metrics(s)
    assert "skewness" in result
    assert "kurtosis" in result
    assert "tail_ratio_95_5" in result
    assert "var_5pct" in result
    assert "cvar_5pct" in result


def test_tail_metrics_var_negative() -> None:
    """VaR at 5% is typically negative (loss tail)."""
    s, _ = _make_returns()
    result = compute_tail_metrics(s)
    # With mixed returns, 5th percentile should be negative
    assert result["var_5pct"] < 0.0


def test_tail_metrics_cvar_le_var() -> None:
    """CVaR (expected shortfall) <= VaR."""
    s, _ = _make_returns()
    result = compute_tail_metrics(s)
    assert result["cvar_5pct"] <= result["var_5pct"] + 1e-10


# ---- Crisis alpha ----

def test_crisis_alpha_identifies_crises() -> None:
    """With synthetic data containing crashes, finds crisis windows."""
    rng = np.random.RandomState(42)
    n = 300
    b = rng.randn(n) * 0.01
    # Inject a crash
    b[100:120] = -0.03
    s = 0.001 + 0.5 * b + rng.randn(n) * 0.002

    result = compute_crisis_alpha(s, b, crisis_threshold=-0.10, window_size=20)
    assert result["n_crises"] >= 1


def test_crisis_alpha_empty_on_calm() -> None:
    """Calm market has no crisis windows."""
    rng = np.random.RandomState(42)
    n = 100
    b = rng.randn(n) * 0.001  # Very low vol
    s = b * 0.5

    result = compute_crisis_alpha(s, b, crisis_threshold=-0.10, window_size=20)
    assert result["n_crises"] == 0


def test_crisis_alpha_has_mean() -> None:
    """Result has mean_crisis_alpha key."""
    s, b = _make_returns()
    result = compute_crisis_alpha(s, b)
    assert "mean_crisis_alpha" in result
    assert isinstance(result["mean_crisis_alpha"], float)


# ---- Report ----

def test_report_sections() -> None:
    """Report has expected section headers."""
    s, b = _make_returns()
    gamma = compute_gamma_proxy(s, b)
    tails = compute_tail_metrics(s)
    crisis = compute_crisis_alpha(s, b)
    report = generate_convexity_report(gamma, tails, crisis)
    assert "# Convexity Validation Report" in report
    assert "## Gamma Proxy" in report
    assert "## Tail Metrics" in report
    assert "## Crisis Alpha" in report


# ---- Bundle builder ----

def test_build_bundle_files(tmp_path) -> None:
    """Bundle directory contains expected files."""
    s, b = _make_returns()
    bundle_dir = tmp_path / "bundle"
    build_convexity_bundle(s.tolist(), b.tolist(), bundle_dir)

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "convexity_metrics.json").is_file()


def test_build_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for convexity type."""
    s, b = _make_returns()
    bundle_dir = tmp_path / "bundle"
    build_convexity_bundle(s.tolist(), b.tolist(), bundle_dir)

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.CONVEXITY


def test_build_bundle_metrics_json(tmp_path) -> None:
    """convexity_metrics.json has expected keys."""
    s, b = _make_returns()
    bundle_dir = tmp_path / "bundle"
    build_convexity_bundle(s.tolist(), b.tolist(), bundle_dir, name="test_conv")

    data = json.loads((bundle_dir / "convexity_metrics.json").read_text())
    assert "gamma_proxy" in data
    assert "tail_metrics" in data
    assert "crisis_alpha" in data
    assert "config" in data
