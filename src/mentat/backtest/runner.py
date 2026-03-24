# Backtest loop and metrics; aligned with Crank's BacktestResult (backtest_engine.rs).

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

import numpy as np
import pandas as pd

from mentat.features.pipeline import compute_features

logger = logging.getLogger(__name__)


@dataclass
class BacktestConfig:
    """Backtest parameters; align with Crank's BacktestConfig where relevant."""

    starting_equity: float = 100_000.0
    taker_fee_rate: float = 0.02  # fraction (e.g. 0.02 = 2% Polymarket taker fee)
    slippage_ticks: float = 0.0  # additive slippage in ticks (1 tick = 1 cent = $0.01)
    size: float = 1.0  # Fixed size per trade (base units); used when position_size_mode == "fixed".
    position_size_mode: Literal["fixed", "fixed_fraction", "kelly", "regime_aware"] = "fixed"
    position_fraction: float = 0.1  # Fraction of current equity per trade when position_size_mode == "fixed_fraction".
    kelly_fraction: float = 0.5  # Fractional Kelly multiplier (0.5 = half Kelly)
    regime_sizing_config: Optional[dict[str, Any]] = None  # Config for regime_aware position sizing
    latency_snapshots: int = 0  # When > 0, fill at this many snapshots after signal (same as Crank).


@dataclass
class BacktestResult:
    """Result metrics; must match Crank's BacktestResult for parity comparison.

    Optional equity_curve and trade_pnls are populated when run_backtest is called
    with return_equity_curve=True (e.g. for export to JSON/CSV).
    """

    total_pnl: float
    total_fees: float
    net_pnl: float
    max_drawdown: float
    num_trades: int
    win_rate: float
    sharpe_ratio: float
    sortino_ratio: float
    final_equity: float
    # Optional; set only when return_equity_curve=True in run_backtest.
    equity_curve: Optional[list[float]] = None
    trade_pnls: Optional[list[float]] = None


def _score_to_signal(score: float, buy_threshold: float = 0.0, sell_threshold: float = 0.0) -> int:
    """Map model score to signal: 1 = buy, -1 = sell, 0 = none."""
    if score > buy_threshold:
        return 1
    if score < sell_threshold:
        return -1
    return 0


def _fill_at_book(
    row: dict, signal: int, cfg: BacktestConfig, current_equity: float | None = None
) -> tuple[float, float] | None:
    """Get fill price and qty from row's book for signal (1=buy, -1=sell). Returns (fill_price, fill_qty) or None."""
    bp = row.get("bid_prices"); bq = row.get("bid_qtys"); ap = row.get("ask_prices"); aq = row.get("ask_qtys")
    bp = [] if bp is None else list(bp)
    bq = [] if bq is None else list(bq)
    ap = [] if ap is None else list(ap)
    aq = [] if aq is None else list(aq)
    if not bp or not ap:
        return None
    if signal == -1:
        fill_price = float(bp[0]) - cfg.slippage_ticks * 0.01
    else:
        fill_price = float(ap[0]) + cfg.slippage_ticks * 0.01
    book_available = float(aq[0]) if signal == 1 else float(bq[0])
    if book_available <= 0 or fill_price <= 0:
        return None
    if cfg.position_size_mode == "fixed_fraction" and current_equity is not None and current_equity > 0:
        target_qty = (current_equity * cfg.position_fraction) / fill_price
        fill_qty = min(target_qty, book_available)
    elif cfg.position_size_mode == "kelly" and current_equity is not None and current_equity > 0:
        # Kelly: size = kelly_fraction * equity / fill_price
        target_qty = (current_equity * cfg.kelly_fraction) / fill_price
        fill_qty = min(target_qty, book_available)
    else:
        fill_qty = min(cfg.size, book_available)
    if fill_qty <= 0:
        return None
    return (fill_price, fill_qty)


def run_backtest(
    df: pd.DataFrame,
    model: Any,
    *,
    config: Optional[BacktestConfig] = None,
    predict_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    buy_threshold: float = 0.0,
    sell_threshold: float = 0.0,
    scaler: Optional[Any] = None,
    feature_indices: Optional[list[int]] = None,
    precomputed_X: Optional[np.ndarray] = None,
    return_equity_curve: bool = False,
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
        feature_indices: Optional list of column indices into the full feature vector; when set,
            only these columns are passed to the model (for pipelines that train on a subset).
        precomputed_X: If set, shape (len(df), n_features); use instead of computing features per row
            (required when window_length > 1 for windowed features).
        return_equity_curve: If True, result.equity_curve and result.trade_pnls are populated.

    Returns:
        BacktestResult with same fields as Crank's BacktestResult; optionally equity_curve and trade_pnls.
    """
    cfg = config or BacktestConfig()
    logger.info(
        "backtest start rows=%d buy_thresh=%.4f sell_thresh=%.4f fee_rate=%.4f slippage_ticks=%.1f",
        len(df), buy_threshold, sell_threshold, cfg.taker_fee_rate, cfg.slippage_ticks,
    )
    if predict_fn is None:
        def predict_fn(X: np.ndarray) -> np.ndarray:
            return model.predict(X)
    use_precomputed = precomputed_X is not None and precomputed_X.shape[0] == len(df)

    position = 0.0
    entry_price = 0.0
    entry_fee = 0.0
    realized_pnl = 0.0
    total_fees = 0.0
    equity_curve = [cfg.starting_equity]
    trade_pnls: list[float] = []
    pending: list[tuple[int, int]] = []  # (fill_at_index, signal)

    rows = df.to_dict("records")
    n_rows = len(rows)

    def apply_fill(fill_price: float, fill_qty: float, fee: float, signal: int) -> None:
        nonlocal position, entry_price, entry_fee, realized_pnl, total_fees, trade_pnls
        total_fees += fee
        if signal == 1:
            if position <= 0:
                position = fill_qty
                entry_price = fill_price
                entry_fee = fee
            else:
                position += fill_qty
                entry_price = (entry_price * (position - fill_qty) + fill_price * fill_qty) / position
                entry_fee += fee
        else:
            if position > 0:
                close_qty = min(position, fill_qty)
                pnl = (fill_price - entry_price) * close_qty
                realized_pnl += pnl
                fee_attr = (entry_fee * close_qty / position) if position != 0 else entry_fee
                trade_pnls.append(pnl - fee_attr - fee)
                position -= close_qty
                if position <= 0:
                    entry_price = 0.0
                    entry_fee = 0.0
                else:
                    entry_fee = entry_fee * (position / (position + close_qty))
            else:
                if position < 0:
                    entry_price = (entry_price * (-position) + fill_price * fill_qty) / (-position + fill_qty)
                    entry_fee += fee
                else:
                    entry_price = fill_price
                    entry_fee = fee
                position = position - fill_qty
        equity_curve.append(cfg.starting_equity + realized_pnl - total_fees)

    for i, row in enumerate(rows):
        # 1) Process pending fills due at this snapshot (Crank parity: fill at delayed bar's book)
        to_remove: list[int] = []
        applied_this_step = False
        for j, (fill_at, sig) in enumerate(pending):
            if fill_at != i:
                continue
            to_remove.append(j)
            current_equity = equity_curve[-1] if equity_curve else cfg.starting_equity
            res = _fill_at_book(row, sig, cfg, current_equity=current_equity)
            if res is None:
                continue
            fill_price, fill_qty = res
            fee = fill_price * fill_qty * (cfg.taker_fee_rate)
            apply_fill(fill_price, fill_qty, fee, sig)
            applied_this_step = True
        for j in reversed(to_remove):
            del pending[j]

        # 2) Model signal at this snapshot
        if use_precomputed:
            X = precomputed_X[i : i + 1].astype(np.float64)
        else:
            X = compute_features(row)
            if X.ndim == 1:
                X = X.reshape(1, -1)
        if feature_indices is not None:
            X = X[:, feature_indices]
        X = np.nan_to_num(X, nan=0.0)
        if X.ndim == 1:
            X = X.reshape(1, -1)
        if scaler is not None:
            X = scaler.transform(X)
        score = float(predict_fn(X)[0])
        signal = _score_to_signal(score, buy_threshold, sell_threshold)

        if signal == 0:
            if not applied_this_step:
                equity_curve.append(equity_curve[-1])
            continue

        if cfg.latency_snapshots == 0:
            current_equity = equity_curve[-1] if equity_curve else cfg.starting_equity
            res = _fill_at_book(row, signal, cfg, current_equity=current_equity)
            if res is not None:
                fill_price, fill_qty = res
                fee = fill_price * fill_qty * (cfg.taker_fee_rate)
                apply_fill(fill_price, fill_qty, fee, signal)
            else:
                equity_curve.append(equity_curve[-1])
        else:
            fill_at = min(i + cfg.latency_snapshots, n_rows - 1)
            pending.append((fill_at, signal))
            equity_curve.append(equity_curve[-1])

    final_equity = cfg.starting_equity + realized_pnl - total_fees
    net_pnl = realized_pnl - total_fees
    max_drawdown = _compute_max_drawdown(equity_curve)
    num_trades = len(trade_pnls)
    win_rate = (sum(1 for p in trade_pnls if p > 0) / num_trades) if num_trades else 0.0
    sharpe_ratio = _compute_sharpe(equity_curve)
    sortino_ratio = _compute_sortino(equity_curve)

    logger.info(
        "backtest done sharpe=%.4f net_pnl=%.2f trades=%d max_dd=%.2f win_rate=%.2f",
        sharpe_ratio, net_pnl, num_trades, max_drawdown, win_rate,
    )
    if num_trades == 0:
        logger.warning("backtest produced zero trades")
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
        equity_curve=equity_curve if return_equity_curve else None,
        trade_pnls=trade_pnls if return_equity_curve else None,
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
