# Backtest loop and metrics; aligned with Crank's BacktestResult (backtest_engine.rs).

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import numpy as np
import pandas as pd

from mentat.features.pipeline import compute_features


@dataclass
class BacktestConfig:
    """Backtest parameters; align with Crank's BacktestConfig where relevant."""

    starting_equity: float = 100_000.0
    taker_fee_bps: float = 10.0
    slippage_bps: float = 0.0
    size: float = 1.0  # Fixed size per trade (base units)


@dataclass
class BacktestResult:
    """Result metrics; must match Crank's BacktestResult for parity comparison."""

    total_pnl: float
    total_fees: float
    net_pnl: float
    max_drawdown: float
    num_trades: int
    win_rate: float
    sharpe_ratio: float
    sortino_ratio: float
    final_equity: float


def _score_to_signal(score: float, buy_threshold: float = 0.0, sell_threshold: float = 0.0) -> int:
    """Map model score to signal: 1 = buy, -1 = sell, 0 = none."""
    if score > buy_threshold:
        return 1
    if score < sell_threshold:
        return -1
    return 0


def run_backtest(
    df: pd.DataFrame,
    model: Any,
    *,
    config: Optional[BacktestConfig] = None,
    predict_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    buy_threshold: float = 0.0,
    sell_threshold: float = 0.0,
    scaler: Optional[Any] = None,
) -> BacktestResult:
    """Run ML backtest: at each snapshot compute features -> model -> signal -> fill -> PnL.

    Fill model: fill at best bid (sell) or best ask (buy) with optional slippage and fees.
    Equity curve is used to compute max_drawdown, sharpe_ratio, sortino_ratio (same defs as Crank).

    Args:
        df: Snapshot DataFrame with timestamp, bid_prices, bid_qtys, ask_prices, ask_qtys.
        model: Sklearn-like model with .predict(X) or use predict_fn.
        config: BacktestConfig; default if None.
        predict_fn: If set, (X) -> scores array; else model.predict(X).
        buy_threshold: Score > this -> buy.
        sell_threshold: Score < this -> sell.
        scaler: Optional StandardScaler; transform features before predict.

    Returns:
        BacktestResult with same fields as Crank's BacktestResult.
    """
    cfg = config or BacktestConfig()
    if predict_fn is None:
        def predict_fn(X: np.ndarray) -> np.ndarray:
            return model.predict(X)

    position = 0.0  # + long, - short
    entry_price = 0.0
    entry_fee = 0.0
    realized_pnl = 0.0
    total_fees = 0.0
    equity_curve = [cfg.starting_equity]
    trade_pnls: list[float] = []

    rows = df.to_dict("records")
    for i, row in enumerate(rows):
        # Features
        X = compute_features(row)
        X = np.nan_to_num(X, nan=0.0)
        if X.ndim == 1:
            X = X.reshape(1, -1)
        if scaler is not None:
            X = scaler.transform(X)
        score = float(predict_fn(X)[0])

        signal = _score_to_signal(score, buy_threshold, sell_threshold)
        if signal == 0:
            equity_curve.append(equity_curve[-1])
            continue

        # Fill at best bid/ask
        bp = row.get("bid_prices")
        bq = row.get("bid_qtys")
        ap = row.get("ask_prices")
        aq = row.get("ask_qtys")
        if bp is None:
            bp = []
        else:
            bp = list(bp)
        if bq is None:
            bq = []
        else:
            bq = list(bq)
        if ap is None:
            ap = []
        else:
            ap = list(ap)
        if aq is None:
            aq = []
        else:
            aq = list(aq)
        if not bp or not ap:
            equity_curve.append(equity_curve[-1])
            continue

        fill_qty = min(cfg.size, float(bq[0]) if signal == -1 else float(aq[0]))
        if fill_qty <= 0:
            equity_curve.append(equity_curve[-1])
            continue

        if signal == -1:  # sell at best bid
            fill_price = float(bp[0]) * (1.0 - cfg.slippage_bps / 10_000.0)
        else:  # buy at best ask
            fill_price = float(ap[0]) * (1.0 + cfg.slippage_bps / 10_000.0)

        fee = fill_price * fill_qty * (cfg.taker_fee_bps / 10_000.0)
        total_fees += fee

        # Round-trip: open on signal, close on opposite; record trade PnL (minus fees) at close.
        if signal == 1:  # buy
            if position <= 0:
                position = fill_qty
                entry_price = fill_price
                entry_fee = fee
            else:
                position += fill_qty
                entry_price = (entry_price * (position - fill_qty) + fill_price * fill_qty) / position
                entry_fee += fee
        else:  # sell
            if position > 0:  # close long
                close_qty = min(position, fill_qty)
                pnl = (fill_price - entry_price) * close_qty
                realized_pnl += pnl
                # Attribute fee to this close (prorate entry_fee if partial close)
                fee_attr = (entry_fee * close_qty / position) if position != 0 else entry_fee
                trade_pnls.append(pnl - fee_attr - fee)
                position -= close_qty
                if position <= 0:
                    entry_price = 0.0
                    entry_fee = 0.0
                else:
                    entry_fee = entry_fee * (position / (position + close_qty))
            else:  # open or add short
                if position < 0:
                    entry_price = (entry_price * (-position) + fill_price * fill_qty) / (-position + fill_qty)
                    entry_fee += fee
                else:
                    entry_price = fill_price
                    entry_fee = fee
                position = position - fill_qty

        equity_curve.append(cfg.starting_equity + realized_pnl - total_fees)

    final_equity = cfg.starting_equity + realized_pnl - total_fees
    net_pnl = realized_pnl - total_fees
    max_drawdown = _compute_max_drawdown(equity_curve)
    num_trades = len(trade_pnls)
    win_rate = (sum(1 for p in trade_pnls if p > 0) / num_trades) if num_trades else 0.0
    sharpe_ratio = _compute_sharpe(equity_curve)
    sortino_ratio = _compute_sortino(equity_curve)

    return BacktestResult(
        total_pnl=realized_pnl,
        total_fees=total_fees,
        net_pnl=net_pnl,
        max_drawdown=max_drawdown,
        num_trades=num_trades,
        win_rate=win_rate,
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        final_equity=final_equity,
    )


def _compute_max_drawdown(equity_curve: list[float]) -> float:
    """Maximum drawdown from peak; same as Crank."""
    peak = 0.0
    max_dd = 0.0
    for e in equity_curve:
        if e > peak:
            peak = e
        dd = peak - e
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _compute_sharpe(equity_curve: list[float]) -> float:
    """Period-over-period returns, then (mean/std)*sqrt(252); same as Crank."""
    if len(equity_curve) < 2:
        return 0.0
    returns = [(equity_curve[i + 1] - equity_curve[i]) / max(equity_curve[i], 1e-12) for i in range(len(equity_curve) - 1)]
    n = len(returns)
    mean = sum(returns) / n
    variance = sum((r - mean) ** 2 for r in returns) / n
    std = variance ** 0.5
    if std < 1e-12:
        return 0.0
    return (mean / std) * (252.0 ** 0.5)


def _compute_sortino(equity_curve: list[float]) -> float:
    """Downside deviation (target 0), annualized; same as Crank."""
    if len(equity_curve) < 2:
        return 0.0
    returns = [(equity_curve[i + 1] - equity_curve[i]) / max(equity_curve[i], 1e-12) for i in range(len(equity_curve) - 1)]
    n = len(returns)
    mean = sum(returns) / n
    target = 0.0
    downside_var = sum((min(r - target, 0.0) ** 2 for r in returns)) / n
    downside_std = downside_var ** 0.5
    if downside_std < 1e-12:
        return 0.0
    return (mean / downside_std) * (252.0 ** 0.5)
