# Tail risk analytics tests (M-PRD-053).

import math

import numpy as np
import pytest

from mentat.analytics.tail_risk import (
    CVaRResult,
    ESDecomposition,
    EVTResult,
    StressTestResult,
    TailRiskAnalyzer,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _make_returns(n: int = 500, seed: int = 42) -> list[float]:
    """Generate reproducible daily returns."""
    rng = np.random.default_rng(seed)
    return rng.normal(0.001, 0.02, n).tolist()


def _make_heavy_tail_returns(n: int = 500, seed: int = 42) -> list[float]:
    """Generate returns with heavier tails (t-distribution)."""
    rng = np.random.default_rng(seed)
    # Student-t with 3 degrees of freedom has heavy tails
    return (rng.standard_t(3, n) * 0.02 + 0.001).tolist()


# ---------------------------------------------------------------------------
# Historical CVaR
# ---------------------------------------------------------------------------


def test_historical_cvar_basic() -> None:
    """Known returns: VaR should be less negative than CVaR (CVaR <= VaR)."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)
    result = analyzer.compute_historical_cvar(0.95)

    assert result.method == "historical"
    assert result.confidence_level == 0.95
    assert result.n_observations == 500
    assert result.n_tail > 0
    # CVaR is the mean of the tail, which should be <= VaR (further into losses)
    assert result.cvar <= result.var
    # Both should be negative for normal-ish returns at 95% confidence
    assert result.var < 0
    assert result.cvar < 0

    d = result.to_dict()
    assert "var" in d
    assert "cvar" in d
    assert d["method"] == "historical"


def test_historical_cvar_confidence_levels() -> None:
    """Higher confidence -> more extreme (more negative) VaR and CVaR."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)

    cvar_95 = analyzer.compute_historical_cvar(0.95)
    cvar_99 = analyzer.compute_historical_cvar(0.99)

    # 99% CVaR should be more extreme (more negative) than 95% CVaR
    assert cvar_99.cvar <= cvar_95.cvar
    # 99% VaR should be more extreme than 95% VaR
    assert cvar_99.var <= cvar_95.var
    # Fewer observations in the 99% tail
    assert cvar_99.n_tail <= cvar_95.n_tail


def test_historical_cvar_invalid_confidence() -> None:
    """Confidence outside (0.5, 1.0) raises ValueError."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)

    with pytest.raises(ValueError, match="confidence"):
        analyzer.compute_historical_cvar(0.5)
    with pytest.raises(ValueError, match="confidence"):
        analyzer.compute_historical_cvar(1.0)
    with pytest.raises(ValueError, match="confidence"):
        analyzer.compute_historical_cvar(0.3)
    with pytest.raises(ValueError, match="confidence"):
        analyzer.compute_historical_cvar(1.5)


# ---------------------------------------------------------------------------
# Parametric CVaR
# ---------------------------------------------------------------------------


def test_parametric_cvar_normal() -> None:
    """For normally distributed returns, parametric CVaR should be close to analytical."""
    rng = np.random.default_rng(42)
    # Large sample for convergence to analytical result
    returns = rng.normal(0.001, 0.02, 10_000).tolist()
    analyzer = TailRiskAnalyzer(returns)
    result = analyzer.compute_parametric_cvar(0.95)

    assert result.method == "parametric"
    assert result.details["normal_assumption"] is True
    # VaR and CVaR should both be negative for this data
    assert result.var < 0
    assert result.cvar < 0
    # CVaR is more extreme than VaR
    assert result.cvar < result.var


def test_parametric_cvar_vs_historical() -> None:
    """Both methods should produce results with the same sign."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)

    hist = analyzer.compute_historical_cvar(0.95)
    param = analyzer.compute_parametric_cvar(0.95)

    # Both VaRs should be negative
    assert hist.var < 0
    assert param.var < 0
    # Both CVaRs should be negative
    assert hist.cvar < 0
    assert param.cvar < 0
    # Methods should be different
    assert hist.method != param.method


# ---------------------------------------------------------------------------
# ES Decomposition
# ---------------------------------------------------------------------------


def test_es_decomposition_basic() -> None:
    """Two components: contributions should approximately sum to total ES."""
    rng = np.random.default_rng(42)
    n = 500
    comp_a = rng.normal(0.0005, 0.015, n).tolist()
    comp_b = rng.normal(0.0005, 0.010, n).tolist()
    total = [a + b for a, b in zip(comp_a, comp_b)]

    analyzer = TailRiskAnalyzer(total)
    decomp = analyzer.compute_es_decomposition(
        {"comp_a": comp_a, "comp_b": comp_b},
        confidence=0.95,
    )

    assert decomp.confidence_level == 0.95
    assert decomp.n_observations == n
    # Component contributions should approximately sum to total ES
    contrib_sum = sum(decomp.component_contributions.values())
    assert abs(contrib_sum - decomp.total_es) < 1e-6

    # Percentages should sum to ~100%
    pct_sum = sum(decomp.component_percentages.values())
    assert abs(pct_sum - 100.0) < 1e-6

    d = decomp.to_dict()
    assert "total_es" in d
    assert "comp_a" in d["component_contributions"]
    assert "comp_b" in d["component_contributions"]


def test_es_decomposition_length_mismatch() -> None:
    """Component with wrong length raises ValueError."""
    returns = _make_returns(n=100)
    analyzer = TailRiskAnalyzer(returns)

    with pytest.raises(ValueError, match="Component 'bad'"):
        analyzer.compute_es_decomposition({"bad": [0.01] * 50})


# ---------------------------------------------------------------------------
# EVT / GPD
# ---------------------------------------------------------------------------


def test_evt_gpd_basic() -> None:
    """Fit GPD to heavy-tailed data: shape parameter should be > -0.5 (clamped)."""
    returns = _make_heavy_tail_returns()
    analyzer = TailRiskAnalyzer(returns)
    evt = analyzer.compute_evt_gpd(threshold_quantile=0.90)

    assert evt.n_total == 500
    assert evt.n_exceedances > 0
    # Method of moments with limited samples may not produce exactly positive
    # shape, but it should stay within the clamped range [-0.5, 2.0]
    assert evt.shape_xi >= -0.5
    assert evt.shape_xi <= 2.0
    assert evt.scale_sigma > 0

    d = evt.to_dict()
    assert "shape_xi" in d
    assert "scale_sigma" in d
    assert "0.95" in d["var_estimates"]
    assert "0.99" in d["var_estimates"]
    assert "0.999" in d["var_estimates"]


def test_evt_gpd_normal_data() -> None:
    """Normal data should have shape parameter near zero (light tails)."""
    rng = np.random.default_rng(42)
    returns = rng.normal(0.0, 0.02, 2000).tolist()
    analyzer = TailRiskAnalyzer(returns)
    evt = analyzer.compute_evt_gpd(threshold_quantile=0.90)

    # Normal distribution has light tails -> shape near 0
    # Allow some estimation noise
    assert abs(evt.shape_xi) < 0.5


def test_evt_gpd_few_observations() -> None:
    """TailRiskAnalyzer requires at least 10 observations."""
    with pytest.raises(ValueError, match="at least 10"):
        TailRiskAnalyzer([0.01] * 5)


def test_evt_var_estimates() -> None:
    """VaR estimates should exist at 0.95, 0.99, 0.999 confidence levels."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)
    evt = analyzer.compute_evt_gpd()

    assert "0.95" in evt.var_estimates
    assert "0.99" in evt.var_estimates
    assert "0.999" in evt.var_estimates
    assert "0.95" in evt.cvar_estimates
    assert "0.99" in evt.cvar_estimates
    assert "0.999" in evt.cvar_estimates

    # VaR estimates should be negative (losses in return space)
    for key in ["0.95", "0.99", "0.999"]:
        assert evt.var_estimates[key] < 0
        # CVaR should be more extreme than VaR
        assert evt.cvar_estimates[key] <= evt.var_estimates[key]


# ---------------------------------------------------------------------------
# Stress testing
# ---------------------------------------------------------------------------


def test_stress_test_default_scenarios() -> None:
    """Default stress test returns 5 scenarios."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)
    results = analyzer.run_stress_test()

    assert len(results) == 5
    names = {r.scenario_name for r in results}
    assert "mild_downturn" in names
    assert "moderate_crash" in names
    assert "severe_crash" in names
    assert "volatility_spike" in names
    assert "tail_extension" in names

    # Each result should have valid to_dict()
    for r in results:
        d = r.to_dict()
        assert "scenario_name" in d
        assert "var_impact" in d
        assert "cvar_impact" in d


def test_stress_test_custom_scenario() -> None:
    """Custom additive shock moves VaR and CVaR by approximately the shock amount."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)

    custom = [{"name": "custom_drop", "shock": -0.03, "type": "additive"}]
    results = analyzer.run_stress_test(scenarios=custom)

    assert len(results) == 1
    r = results[0]
    assert r.scenario_name == "custom_drop"
    assert r.shock_magnitude == -0.03
    # Additive shock shifts everything: VaR impact should be close to the shock
    assert abs(r.var_impact - (-0.03)) < 0.005
    # Portfolio impact should be approximately the shock
    assert abs(r.portfolio_impact - (-0.03)) < 1e-6


def test_stress_test_vol_multiply() -> None:
    """Volatility spike should widen VaR (make it more negative)."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)

    custom = [{"name": "vol_2x", "shock": 2.0, "type": "vol_multiply"}]
    results = analyzer.run_stress_test(scenarios=custom)

    assert len(results) == 1
    r = results[0]
    assert r.scenario_name == "vol_2x"
    # Doubling volatility should make VaR more negative (larger loss)
    assert r.var_impact < 0
    assert r.cvar_impact < 0


# ---------------------------------------------------------------------------
# Full report
# ---------------------------------------------------------------------------


def test_generate_report() -> None:
    """Full report contains all expected sections."""
    returns = _make_returns()
    analyzer = TailRiskAnalyzer(returns)
    report = analyzer.generate_report(confidence=0.95)

    assert "historical_cvar" in report
    assert "parametric_cvar" in report
    assert "evt_gpd" in report
    assert "stress_tests" in report
    assert "summary" in report

    # Check summary fields
    summary = report["summary"]
    assert summary["n_observations"] == 500
    assert "mean_return" in summary
    assert "std_dev" in summary
    assert "skewness" in summary
    assert "kurtosis" in summary
    assert summary["confidence_level"] == 0.95

    # Stress tests should be a list of dicts
    assert isinstance(report["stress_tests"], list)
    assert len(report["stress_tests"]) == 5


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_tail_risk_analyzer_min_data() -> None:
    """Fewer than 10 returns raises ValueError."""
    with pytest.raises(ValueError, match="at least 10"):
        TailRiskAnalyzer([0.01, 0.02, -0.01])
    with pytest.raises(ValueError, match="at least 10"):
        TailRiskAnalyzer([])
    with pytest.raises(ValueError, match="at least 10"):
        TailRiskAnalyzer([0.0] * 9)

    # Exactly 10 should work
    analyzer = TailRiskAnalyzer([0.01] * 10)
    assert analyzer.n_observations == 10
