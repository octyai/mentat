# Backtest tests: result structure matches Crank BacktestResult; metrics computed.

import numpy as np
import pandas as pd
import pytest

from mentat.backtest import run_backtest, BacktestConfig, BacktestResult
from mentat.backtest.scenarios import BACKTEST_SCENARIOS, apply_scenario


def _dummy_df(n: int = 5) -> pd.DataFrame:
    return pd.DataFrame({
        "timestamp": list(range(1000, 1000 + n)),
        "bid_prices": [[100.0 - i * 0.01] for i in range(n)],
        "bid_qtys": [[1.0] * 1] * n,
        "ask_prices": [[101.0 + i * 0.01] for i in range(n)],
        "ask_qtys": [[1.0] * 1] * n,
    })


def test_apply_scenario_overrides_config() -> None:
    """apply_scenario returns config with scenario overrides (e.g. high_slippage)."""
    base = BacktestConfig(slippage_ticks=0.0, taker_fee_rate=0.02)
    out = apply_scenario(base, "high_slippage")
    assert out.slippage_ticks == 5.0
    assert out.taker_fee_rate == 0.03
    # Unknown scenario returns base unchanged
    out2 = apply_scenario(base, "unknown")
    assert out2.slippage_ticks == base.slippage_ticks


def test_backtest_result_has_all_crank_fields() -> None:
    """BacktestResult must have same fields as Crank for parity."""
    df = _dummy_df(10)
    # Model that always predicts 0 (no trades)
    class NoTradeModel:
        def predict(self, X):
            return np.zeros(X.shape[0])
    result = run_backtest(df, NoTradeModel(), config=BacktestConfig())
    assert hasattr(result, "total_pnl")
    assert hasattr(result, "total_fees")
    assert hasattr(result, "net_pnl")
    assert hasattr(result, "max_drawdown")
    assert hasattr(result, "num_trades")
    assert hasattr(result, "win_rate")
    assert hasattr(result, "sharpe_ratio")
    assert hasattr(result, "sortino_ratio")
    assert hasattr(result, "final_equity")


def test_backtest_return_equity_curve() -> None:
    """When return_equity_curve=True, result has equity_curve and trade_pnls populated."""
    class NoTradeModel:
        def predict(self, X):
            return np.zeros(X.shape[0])
    df = _dummy_df(5)
    result = run_backtest(
        df, NoTradeModel(), config=BacktestConfig(), return_equity_curve=True
    )
    assert result.equity_curve is not None
    assert result.trade_pnls is not None
    assert len(result.equity_curve) == len(df) + 1  # initial + per row
    assert result.equity_curve[0] == BacktestConfig().starting_equity
    assert result.num_trades == len(result.trade_pnls)


def test_backtest_fixed_fraction_position_sizing() -> None:
    """Backtest runs with position_size_mode=fixed_fraction (qty scales with equity)."""
    class AlwaysBuyModel:
        def predict(self, X):
            return np.ones(X.shape[0])
    df = _dummy_df(10)
    cfg = BacktestConfig(position_size_mode="fixed_fraction", position_fraction=0.1, starting_equity=10_000.0)
    result = run_backtest(df, AlwaysBuyModel(), config=cfg)
    assert result.final_equity != cfg.starting_equity or result.num_trades == 0
    assert hasattr(result, "num_trades")


def test_backtest_no_trades() -> None:
    class NoTradeModel:
        def predict(self, X):
            return np.zeros(X.shape[0])
    df = _dummy_df(5)
    result = run_backtest(df, NoTradeModel(), config=BacktestConfig())
    assert result.num_trades == 0
    assert result.total_pnl == 0.0
    assert result.total_fees == 0.0
    assert result.net_pnl == 0.0
    assert result.final_equity == BacktestConfig().starting_equity
    assert result.win_rate == 0.0


def test_backtest_with_trades() -> None:
    # Rows 0-3: bid_qtys > ask_qtys -> positive imbalance -> buy; rows 4-6: negative -> sell
    df = pd.DataFrame({
        "timestamp": list(range(1000, 1010)),
        "bid_prices": [[100.0]] * 10,
        "bid_qtys": [[2.0]] * 4 + [[0.5]] * 6,
        "ask_prices": [[101.0]] * 10,
        "ask_qtys": [[0.5]] * 4 + [[2.0]] * 6,
    })
    # Model: predict 0.5 when first feature (imbalance) > 0, else -0.5
    class DummyModel:
        def predict(self, X):
            out = np.where(X[:, 0] > 0, 0.5, -0.5)
            return out
    result = run_backtest(
        df,
        DummyModel(),
        config=BacktestConfig(size=0.5, taker_fee_rate=0),
        buy_threshold=0.3,
        sell_threshold=-0.3,
    )
    assert result.num_trades >= 1
    assert result.final_equity == result.total_pnl - result.total_fees + BacktestConfig().starting_equity
    assert result.net_pnl == result.total_pnl - result.total_fees
    assert 0 <= result.win_rate <= 1
    assert result.max_drawdown >= 0


def test_backtest_latency_snapshots() -> None:
    """With latency_snapshots=1, fills occur one bar later; metrics can differ from latency=0."""
    df = pd.DataFrame({
        "timestamp": list(range(1000, 1010)),
        "bid_prices": [[100.0]] * 10,
        "bid_qtys": [[2.0]] * 4 + [[0.5]] * 6,
        "ask_prices": [[101.0]] * 10,
        "ask_qtys": [[0.5]] * 4 + [[2.0]] * 6,
    })
    class DummyModel:
        def predict(self, X):
            return np.where(X[:, 0] > 0, 0.5, -0.5)

    result0 = run_backtest(
        df,
        DummyModel(),
        config=BacktestConfig(size=0.5, taker_fee_rate=0, latency_snapshots=0),
        buy_threshold=0.3,
        sell_threshold=-0.3,
    )
    result1 = run_backtest(
        df,
        DummyModel(),
        config=BacktestConfig(size=0.5, taker_fee_rate=0, latency_snapshots=1),
        buy_threshold=0.3,
        sell_threshold=-0.3,
    )
    assert result0.num_trades >= 1
    assert result1.num_trades >= 1
    # Fill prices come from delayed bar; net_pnl may differ
    assert result0.final_equity == BacktestConfig().starting_equity + result0.net_pnl
    assert result1.final_equity == BacktestConfig().starting_equity + result1.net_pnl
