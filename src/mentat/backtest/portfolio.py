"""Portfolio-level backtesting: multi-strategy, rebalancing, correlation-aware risk."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class PortfolioBacktestConfig:
    """Configuration for portfolio-level backtesting."""
    strategies: list[dict[str, Any]] = field(default_factory=list)
    allocation_method: str = "equal_weight"  # "equal_weight" | "risk_parity" | "mean_variance"
    rebalance_frequency: int = 20  # bars between rebalances
    starting_equity: float = 100_000.0
    correlation_lookback: int = 60


def run_portfolio_backtest(
    strategy_results: list[dict[str, Any]],
    config: PortfolioBacktestConfig,
) -> dict[str, Any]:
    """Run portfolio-level backtest combining multiple strategy equity curves.

    Each strategy_result must have 'name', 'equity_curve' (list of floats),
    and optionally 'trade_pnls'.
    """
    if not strategy_results:
        return {"error": "No strategy results provided"}

    n_strategies = len(strategy_results)

    # Extract equity curves and normalize to returns
    curves = []
    names = []
    for sr in strategy_results:
        curve = sr.get("equity_curve", [])
        if len(curve) < 2:
            continue
        curves.append(np.array(curve, dtype=float))
        names.append(sr.get("name", f"strategy_{len(names)}"))

    if not curves:
        return {"error": "No valid equity curves"}

    # Align to shortest curve
    min_len = min(len(c) for c in curves)
    curves = [c[:min_len] for c in curves]

    # Compute returns
    returns_matrix = np.zeros((min_len - 1, len(curves)))
    for i, curve in enumerate(curves):
        returns_matrix[:, i] = np.diff(curve) / np.maximum(curve[:-1], 1e-10)

    # Allocate weights
    weights = _compute_weights(returns_matrix, config)

    # Build combined equity curve with rebalancing
    combined_equity = [config.starting_equity]
    current_weights = weights.copy()

    for t in range(len(returns_matrix)):
        # Rebalance
        if t > 0 and t % config.rebalance_frequency == 0:
            # Use recent returns for weight update
            lookback = min(t, config.correlation_lookback)
            recent_returns = returns_matrix[t - lookback:t]
            current_weights = _compute_weights(recent_returns, config)

        portfolio_return = np.dot(current_weights, returns_matrix[t])
        combined_equity.append(combined_equity[-1] * (1 + portfolio_return))

    combined = np.array(combined_equity)

    # Portfolio metrics
    portfolio_returns = np.diff(combined) / np.maximum(combined[:-1], 1e-10)

    metrics = _compute_portfolio_metrics(combined, portfolio_returns)

    # Per-strategy attribution
    attribution = _compute_attribution(returns_matrix, current_weights, names)

    # Correlation matrix
    if returns_matrix.shape[1] > 1 and returns_matrix.shape[0] > 5:
        corr = np.corrcoef(returns_matrix.T)
        corr_dict = {}
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                key = f"{names[i]}_vs_{names[j]}"
                val = float(corr[i, j]) if not np.isnan(corr[i, j]) else 0.0
                corr_dict[key] = val
    else:
        corr_dict = {}

    return {
        "n_strategies": len(names),
        "strategy_names": names,
        "weights": current_weights.tolist(),
        "equity_curve": combined.tolist(),
        "metrics": metrics,
        "attribution": attribution,
        "correlations": corr_dict,
        "rebalance_frequency": config.rebalance_frequency,
        "allocation_method": config.allocation_method,
    }


def _compute_weights(returns: np.ndarray, config: PortfolioBacktestConfig) -> np.ndarray:
    """Compute portfolio weights based on allocation method."""
    n = returns.shape[1] if returns.ndim > 1 else 1

    if config.allocation_method == "equal_weight" or n < 2:
        return np.ones(n) / n

    if config.allocation_method == "risk_parity":
        # Inverse volatility
        vols = np.std(returns, axis=0)
        vols = np.maximum(vols, 1e-10)
        inv_vols = 1.0 / vols
        return inv_vols / inv_vols.sum()

    if config.allocation_method == "mean_variance":
        # Simple mean-variance (Sharpe maximization)
        means = np.mean(returns, axis=0)
        cov = np.cov(returns.T) if returns.shape[0] > returns.shape[1] else np.eye(n) * 0.01
        # Add regularization
        cov += np.eye(n) * 1e-6
        try:
            inv_cov = np.linalg.inv(cov)
            weights = inv_cov @ means
            weights = np.maximum(weights, 0)  # long-only constraint
            total = weights.sum()
            return weights / total if total > 0 else np.ones(n) / n
        except np.linalg.LinAlgError:
            return np.ones(n) / n

    return np.ones(n) / n


def _compute_portfolio_metrics(equity: np.ndarray, returns: np.ndarray) -> dict[str, float]:
    """Compute portfolio-level performance metrics."""
    if len(returns) == 0:
        return {}

    total_return = (equity[-1] - equity[0]) / equity[0] if equity[0] > 0 else 0

    # Drawdown
    peak = np.maximum.accumulate(equity)
    drawdown = (peak - equity) / np.maximum(peak, 1e-10)
    max_drawdown = float(np.max(drawdown))

    # Sharpe
    mean_ret = np.mean(returns)
    std_ret = np.std(returns)
    sharpe = float(mean_ret / std_ret * np.sqrt(252)) if std_ret > 1e-10 else 0.0

    # Sortino
    downside = returns[returns < 0]
    downside_std = np.std(downside) if len(downside) > 0 else 1e-10
    sortino = float(mean_ret / downside_std * np.sqrt(252)) if downside_std > 1e-10 else 0.0

    # Calmar
    calmar = float(total_return / max_drawdown) if max_drawdown > 1e-10 else 0.0

    return {
        "total_return_pct": round(total_return * 100, 4),
        "max_drawdown_pct": round(max_drawdown * 100, 4),
        "sharpe_ratio": round(sharpe, 4),
        "sortino_ratio": round(sortino, 4),
        "calmar_ratio": round(calmar, 4),
        "final_equity": round(float(equity[-1]), 2),
        "n_periods": len(returns),
    }


def _compute_attribution(
    returns_matrix: np.ndarray,
    weights: np.ndarray,
    names: list[str],
) -> list[dict[str, Any]]:
    """Per-strategy PnL and risk contribution."""
    attribution = []
    total_weighted_return = np.sum(returns_matrix @ weights)

    for i, name in enumerate(names):
        strat_returns = returns_matrix[:, i]
        weighted_contrib = weights[i] * np.sum(strat_returns)
        risk_contrib = weights[i] * np.std(strat_returns)

        attribution.append({
            "strategy": name,
            "weight": round(float(weights[i]), 4),
            "pnl_contribution": round(float(weighted_contrib), 6),
            "pnl_contribution_pct": round(
                float(weighted_contrib / total_weighted_return * 100) if abs(total_weighted_return) > 1e-10 else 0, 2
            ),
            "risk_contribution": round(float(risk_contrib), 6),
            "standalone_sharpe": round(
                float(np.mean(strat_returns) / np.std(strat_returns) * np.sqrt(252))
                if np.std(strat_returns) > 1e-10 else 0.0, 4
            ),
        })
    return attribution
