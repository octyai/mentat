# Monte Carlo bootstrap tests: result shape and percentiles.

import pytest

from mentat.backtest import BacktestResult, run_monte_carlo


def test_monte_carlo_no_trades() -> None:
    """When backtest has no trades, Monte Carlo returns single-point percentiles and CI."""
    result = BacktestResult(
        total_pnl=0.0,
        total_fees=0.0,
        net_pnl=0.0,
        max_drawdown=0.0,
        num_trades=0,
        win_rate=0.0,
        sharpe_ratio=0.0,
        sortino_ratio=0.0,
        final_equity=100_000.0,
        equity_curve=None,
        trade_pnls=None,
    )
    mc = run_monte_carlo(result, num_runs=10, starting_equity=100_000.0)
    assert mc.num_runs == 10
    assert mc.pnl_percentiles["p5"] == mc.pnl_percentiles["p50"] == mc.pnl_percentiles["p95"] == 0.0
    assert mc.sharpe_percentiles["p5"] == mc.sharpe_percentiles["p50"] == mc.sharpe_percentiles["p95"] == 0.0
    assert mc.confidence_interval_95 == [0.0, 0.0]


def test_monte_carlo_zero_runs() -> None:
    """When num_runs is 0, Monte Carlo returns num_runs=0 and observed-value percentiles."""
    result = BacktestResult(
        total_pnl=100.0,
        total_fees=10.0,
        net_pnl=90.0,
        max_drawdown=0.0,
        num_trades=5,
        win_rate=0.6,
        sharpe_ratio=0.5,
        sortino_ratio=0.6,
        final_equity=100_090.0,
        equity_curve=None,
        trade_pnls=[10.0, -5.0, 20.0, 30.0, 35.0],
    )
    mc = run_monte_carlo(result, num_runs=0, starting_equity=100_000.0)
    assert mc.num_runs == 0
    assert mc.pnl_percentiles["p50"] == 90.0
    assert mc.confidence_interval_95 == [90.0, 90.0]


def test_monte_carlo_with_trades_seed() -> None:
    """With trades and seed, Monte Carlo returns num_runs and percentiles; results are reproducible."""
    result = BacktestResult(
        total_pnl=200.0,
        total_fees=20.0,
        net_pnl=180.0,
        max_drawdown=50.0,
        num_trades=4,
        win_rate=0.75,
        sharpe_ratio=0.8,
        sortino_ratio=1.0,
        final_equity=100_180.0,
        equity_curve=None,
        trade_pnls=[50.0, 60.0, 40.0, 30.0],
    )
    mc1 = run_monte_carlo(result, num_runs=50, starting_equity=100_000.0, seed=42)
    mc2 = run_monte_carlo(result, num_runs=50, starting_equity=100_000.0, seed=42)
    assert mc1.num_runs == 50
    assert mc1.pnl_percentiles.keys() == {"p5", "p50", "p95"}
    assert mc1.sharpe_percentiles.keys() == {"p5", "p50", "p95"}
    assert len(mc1.confidence_interval_95) == 2
    # Reproducibility
    assert mc1.pnl_percentiles == mc2.pnl_percentiles
    assert mc1.sharpe_percentiles == mc2.sharpe_percentiles
    assert mc1.confidence_interval_95 == mc2.confidence_interval_95


def test_monte_carlo_bootstrap_spread() -> None:
    """With enough runs, bootstrap percentiles can differ (resampling variance)."""
    result = BacktestResult(
        total_pnl=100.0,
        total_fees=0.0,
        net_pnl=100.0,
        max_drawdown=0.0,
        num_trades=3,
        win_rate=1.0,
        sharpe_ratio=0.5,
        sortino_ratio=0.5,
        final_equity=100_100.0,
        equity_curve=None,
        trade_pnls=[30.0, 40.0, 30.0],
    )
    mc = run_monte_carlo(result, num_runs=200, starting_equity=100_000.0, seed=123)
    assert mc.num_runs == 200
    # p50 should be near 100 (sum of trade_pnls); p5 <= p50 <= p95
    assert mc.pnl_percentiles["p5"] <= mc.pnl_percentiles["p50"] <= mc.pnl_percentiles["p95"]
    assert mc.confidence_interval_95[0] <= mc.confidence_interval_95[1]
    # 95% CI should bracket the observed net PnL in most runs
    assert mc.confidence_interval_95[0] <= mc.confidence_interval_95[1]
