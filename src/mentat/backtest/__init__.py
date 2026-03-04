# ML backtest: features -> model -> signal -> PnL. Metrics align with Crank BacktestResult.

from mentat.backtest.ab_stats import StatTestResult, bootstrap_ci, cohens_d, compute_stat_test, paired_ttest
from mentat.backtest.ab_test import ABTestConfig, ABTestResult, ModelMetrics, run_ab_test
from mentat.backtest.monte_carlo import MonteCarloResult, run_monte_carlo
from mentat.backtest.onnx_runner import run_backtest_onnx
from mentat.backtest.runner import BacktestConfig, BacktestResult, run_backtest
from mentat.backtest.scenarios import BACKTEST_SCENARIOS, apply_scenario

__all__ = [
    "BACKTEST_SCENARIOS",
    "apply_scenario",
    "run_backtest",
    "run_backtest_onnx",
    "run_monte_carlo",
    "MonteCarloResult",
    "BacktestConfig",
    "BacktestResult",
    "StatTestResult",
    "compute_stat_test",
    "cohens_d",
    "paired_ttest",
    "bootstrap_ci",
    "ABTestConfig",
    "ABTestResult",
    "ModelMetrics",
    "run_ab_test",
]
