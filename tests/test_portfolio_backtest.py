"""Tests for portfolio-level backtesting (M-PRD-117)."""

from __future__ import annotations

import numpy as np


def _make_equity_curves():
    """Generate mock strategy results with equity curves."""
    rng = np.random.RandomState(42)
    n = 100
    curve1 = 100000 + np.cumsum(rng.randn(n) * 100)
    curve2 = 100000 + np.cumsum(rng.randn(n) * 150)
    curve3 = 100000 + np.cumsum(rng.randn(n) * 80)
    return [
        {"name": "momentum", "equity_curve": curve1.tolist()},
        {"name": "mean_reversion", "equity_curve": curve2.tolist()},
        {"name": "trend_follow", "equity_curve": curve3.tolist()},
    ]


def test_portfolio_equal_weight():
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig
    results = _make_equity_curves()
    config = PortfolioBacktestConfig(allocation_method="equal_weight")
    out = run_portfolio_backtest(results, config)
    assert out["n_strategies"] == 3
    assert len(out["equity_curve"]) > 1
    assert "metrics" in out


def test_portfolio_risk_parity():
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig
    results = _make_equity_curves()
    config = PortfolioBacktestConfig(allocation_method="risk_parity")
    out = run_portfolio_backtest(results, config)
    assert abs(sum(out["weights"]) - 1.0) < 0.01


def test_portfolio_metrics():
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig
    results = _make_equity_curves()
    out = run_portfolio_backtest(results, PortfolioBacktestConfig())
    m = out["metrics"]
    assert "sharpe_ratio" in m
    assert "max_drawdown_pct" in m
    assert "sortino_ratio" in m
    assert "calmar_ratio" in m


def test_portfolio_attribution():
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig
    results = _make_equity_curves()
    out = run_portfolio_backtest(results, PortfolioBacktestConfig())
    assert len(out["attribution"]) == 3
    for a in out["attribution"]:
        assert "weight" in a
        assert "pnl_contribution" in a


def test_portfolio_correlations():
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig
    results = _make_equity_curves()
    out = run_portfolio_backtest(results, PortfolioBacktestConfig())
    assert isinstance(out["correlations"], dict)


def test_attribution_module():
    from mentat.backtest.attribution import compute_attribution
    rng = np.random.RandomState(42)
    returns = {
        "a": rng.randn(50),
        "b": rng.randn(50),
    }
    weights = {"a": 0.6, "b": 0.4}
    result = compute_attribution(returns, weights)
    assert "pnl_contribution" in result
    assert "risk_contribution" in result
    assert "interactions" in result


def test_bundle_type():
    from mentat.export.artifact_schema import BundleType
    assert hasattr(BundleType, "PORTFOLIO_BACKTEST")
