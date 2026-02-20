# ML backtest: features -> model -> signal -> PnL. Metrics align with Crank BacktestResult.

from mentat.backtest.onnx_runner import run_backtest_onnx
from mentat.backtest.runner import BacktestConfig, BacktestResult, run_backtest
from mentat.backtest.scenarios import BACKTEST_SCENARIOS, apply_scenario

__all__ = [
    "BACKTEST_SCENARIOS",
    "apply_scenario",
    "run_backtest",
    "run_backtest_onnx",
    "BacktestConfig",
    "BacktestResult",
]
