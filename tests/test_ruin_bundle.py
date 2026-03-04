# Tests for ruin simulator bundle: binary model, block bootstrap, sizing bands, bundle builder.

import json

import numpy as np
import pytest

from mentat.backtest.ruin import (
    build_ruin_bundle,
    compute_binary_ruin_probability,
    compute_sizing_bands,
    generate_ruin_report,
    simulate_ruin_curve,
)
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_trade_pnls(n: int = 200, seed: int = 42) -> list[float]:
    """Generate synthetic trade PnLs with positive edge."""
    rng = np.random.RandomState(seed)
    # ~55% win rate, avg win slightly > avg loss
    wins = rng.uniform(50, 300, int(n * 0.55))
    losses = -rng.uniform(50, 250, n - len(wins))
    pnls = np.concatenate([wins, losses])
    rng.shuffle(pnls)
    return pnls.tolist()


# ---- Task 1: Binary ruin probability ----

def test_binary_ruin_zero_win_rate() -> None:
    """P(ruin) = 1.0 when win_rate = 0."""
    assert compute_binary_ruin_probability(0.0, 2.0, 0.1) == 1.0


def test_binary_ruin_perfect_win_rate() -> None:
    """P(ruin) = 0.0 when win_rate = 1."""
    assert compute_binary_ruin_probability(1.0, 2.0, 0.1) == 0.0


def test_binary_ruin_increases_with_fraction() -> None:
    """Higher fraction → higher P(ruin)."""
    p1 = compute_binary_ruin_probability(0.55, 1.5, 0.05)
    p2 = compute_binary_ruin_probability(0.55, 1.5, 0.20)
    assert p2 >= p1


def test_binary_ruin_bounded() -> None:
    """P(ruin) is always in [0, 1]."""
    for wr in [0.3, 0.5, 0.6, 0.8]:
        for pr in [0.5, 1.0, 2.0]:
            for f in [0.01, 0.1, 0.5]:
                p = compute_binary_ruin_probability(wr, pr, f)
                assert 0.0 <= p <= 1.0, f"P(ruin)={p} for wr={wr}, pr={pr}, f={f}"


# ---- Task 2: Block bootstrap simulator ----

def test_ruin_curve_monotonic() -> None:
    """P(ruin) should generally increase with fraction (allowing for noise)."""
    pnls = _make_trade_pnls()
    fractions = [0.05, 0.10, 0.20, 0.30, 0.40]
    curve = simulate_ruin_curve(pnls, fractions=fractions, n_runs=200, seed=42)
    # Allow some noise but overall trend should be increasing
    p_ruins = [pt.p_ruin for pt in curve]
    # First should be <= last (higher fraction = more risk)
    assert p_ruins[0] <= p_ruins[-1] + 0.05  # allow tiny noise margin


def test_ruin_curve_deterministic() -> None:
    """Same seed produces same results."""
    pnls = _make_trade_pnls()
    fractions = [0.05, 0.10, 0.20]
    c1 = simulate_ruin_curve(pnls, fractions=fractions, n_runs=100, seed=42)
    c2 = simulate_ruin_curve(pnls, fractions=fractions, n_runs=100, seed=42)
    for p1, p2 in zip(c1, c2):
        assert p1.p_ruin == p2.p_ruin
        assert p1.mean_drawdown == p2.mean_drawdown


def test_ruin_curve_empty_trades() -> None:
    """Empty trade list returns empty curve."""
    curve = simulate_ruin_curve([], n_runs=100, seed=42)
    assert curve == []


def test_ruin_curve_has_drawdown_stats() -> None:
    """Each point has mean and p95 drawdown."""
    pnls = _make_trade_pnls()
    curve = simulate_ruin_curve(pnls, fractions=[0.10], n_runs=100, seed=42)
    assert len(curve) == 1
    assert curve[0].mean_drawdown >= 0.0
    assert curve[0].p95_drawdown >= curve[0].mean_drawdown


# ---- Task 3: Sizing bands ----

def test_sizing_bands_ordering() -> None:
    """Conservative < moderate < aggressive (or equal if all 0)."""
    pnls = _make_trade_pnls()
    fractions = [round(0.01 * i, 2) for i in range(1, 31)]
    curve = simulate_ruin_curve(pnls, fractions=fractions, n_runs=200, seed=42)
    sizing = compute_sizing_bands(curve)
    assert sizing.conservative <= sizing.moderate
    assert sizing.moderate <= sizing.aggressive


def test_sizing_bands_in_range() -> None:
    """All sizing bands are in [0, max_fraction]."""
    pnls = _make_trade_pnls()
    fractions = [round(0.01 * i, 2) for i in range(1, 31)]
    curve = simulate_ruin_curve(pnls, fractions=fractions, n_runs=200, seed=42)
    sizing = compute_sizing_bands(curve)
    assert 0.0 <= sizing.conservative <= 0.30
    assert 0.0 <= sizing.moderate <= 0.30
    assert 0.0 <= sizing.aggressive <= 0.30


# ---- Task 5: Report ----

def test_report_sections() -> None:
    """Report contains expected section headers."""
    pnls = _make_trade_pnls()
    fractions = [0.05, 0.10, 0.20]
    curve = simulate_ruin_curve(pnls, fractions=fractions, n_runs=100, seed=42)
    sizing = compute_sizing_bands(curve)
    report = generate_ruin_report(curve, sizing, trade_stats={"n_trades": 200})
    assert "# Risk-of-Ruin Report" in report
    assert "## Sizing Bands" in report
    assert "## Ruin Curve" in report
    assert "Conservative" in report


# ---- Task 4: build_ruin_bundle ----

def test_build_bundle_files(tmp_path) -> None:
    """Bundle directory contains expected files."""
    pnls = _make_trade_pnls()
    bundle_dir = tmp_path / "bundle"
    build_ruin_bundle(pnls, bundle_dir, n_runs=100, seed=42,
                      fractions=[0.05, 0.10, 0.20])

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "ruin_curve.json").is_file()
    assert (bundle_dir / "scenario_bundle.json").is_file()


def test_build_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for ruin type."""
    pnls = _make_trade_pnls()
    bundle_dir = tmp_path / "bundle"
    build_ruin_bundle(pnls, bundle_dir, n_runs=100, seed=42,
                      fractions=[0.05, 0.10, 0.20])

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.RUIN


def test_build_bundle_ruin_curve_json(tmp_path) -> None:
    """ruin_curve.json has expected keys."""
    pnls = _make_trade_pnls()
    bundle_dir = tmp_path / "bundle"
    build_ruin_bundle(pnls, bundle_dir, n_runs=100, seed=42,
                      fractions=[0.05, 0.10, 0.20])

    data = json.loads((bundle_dir / "ruin_curve.json").read_text())
    assert "curve" in data
    assert "sizing_bands" in data
    assert "trade_stats" in data
    assert len(data["curve"]) == 3


def test_build_bundle_with_scenario(tmp_path) -> None:
    """Bundle with scenario produces scenario_bundle.json entries."""
    pnls = _make_trade_pnls()
    # Stress scenario: double the losses
    stress_pnls = [p * 2.0 if p < 0 else p for p in pnls]
    bundle_dir = tmp_path / "bundle"
    build_ruin_bundle(
        pnls, bundle_dir, n_runs=100, seed=42,
        fractions=[0.05, 0.10],
        scenarios=[{"name": "double_loss", "trade_pnls": stress_pnls}],
    )

    data = json.loads((bundle_dir / "scenario_bundle.json").read_text())
    assert len(data["scenarios"]) == 1
    assert data["scenarios"][0]["name"] == "double_loss"


def test_build_bundle_deterministic(tmp_path) -> None:
    """Same seed produces same bundle content."""
    pnls = _make_trade_pnls()
    b1 = tmp_path / "b1"
    b2 = tmp_path / "b2"
    build_ruin_bundle(pnls, b1, n_runs=100, seed=42, fractions=[0.05, 0.10])
    build_ruin_bundle(pnls, b2, n_runs=100, seed=42, fractions=[0.05, 0.10])

    d1 = json.loads((b1 / "ruin_curve.json").read_text())
    d2 = json.loads((b2 / "ruin_curve.json").read_text())
    assert d1["curve"] == d2["curve"]
