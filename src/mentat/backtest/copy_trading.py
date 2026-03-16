# Copy-trading portfolio backtester: replay historical leader trades through
# the discovery → portfolio → rebalancing pipeline in simulation.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class LeaderTradeStream:
    """Historical trade stream for one leader."""

    address: str
    venue: str
    trades: list[dict[str, Any]] = field(default_factory=list)
    quality_score: float = 50.0
    fee_rate: float = 0.02

    def pnl_series(self) -> list[float]:
        """Extract PnL from trades in chronological order."""
        pnls = []
        for t in self.trades:
            pnl = t.get("pnl", t.get("profit", 0.0))
            pnls.append(float(pnl))
        return pnls

    def cumulative_equity(self, starting: float = 10000.0) -> list[float]:
        """Build equity curve from trade PnLs."""
        equity = [starting]
        for pnl in self.pnl_series():
            equity.append(equity[-1] + pnl)
        return equity


@dataclass
class CopyTradingBacktestConfig:
    """Configuration for copy-trading backtest."""

    starting_equity: float = 100_000.0
    rebalance_every_n_trades: int = 50
    min_quality: float = 40.0
    min_trades_per_leader: int = 10
    max_venue_pct: float = 0.60
    fee_adjusted: bool = True
    allocation_method: str = "edge_weighted"  # "equal_weight" | "edge_weighted" | "quality_weighted"


@dataclass
class CopyTradingBacktestResult:
    """Result of a copy-trading backtest."""

    equity_curve: list[float]
    metrics: dict[str, float]
    leader_attribution: list[dict[str, Any]]
    rebalance_log: list[dict[str, Any]]
    config: dict[str, Any]
    n_leaders: int
    n_trades_total: int
    venues_used: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "equity_curve": self.equity_curve,
            "metrics": self.metrics,
            "leader_attribution": self.leader_attribution,
            "rebalance_log": self.rebalance_log,
            "config": self.config,
            "n_leaders": self.n_leaders,
            "n_trades_total": self.n_trades_total,
            "venues_used": self.venues_used,
        }


def run_copy_trading_backtest(
    leader_streams: list[LeaderTradeStream],
    config: CopyTradingBacktestConfig | None = None,
) -> CopyTradingBacktestResult:
    """Replay historical leader trades through the copy-trading pipeline.

    Steps:
    1. Filter leaders by quality and minimum trades
    2. Compute initial portfolio weights
    3. Walk through trades chronologically, applying weights
    4. Rebalance periodically based on updated performance
    5. Compute 5-factor attribution per leader
    6. Return equity curve and metrics
    """
    if config is None:
        config = CopyTradingBacktestConfig()

    # Filter leaders
    eligible = [
        ls for ls in leader_streams
        if ls.quality_score >= config.min_quality
        and len(ls.trades) >= config.min_trades_per_leader
    ]

    if not eligible:
        return CopyTradingBacktestResult(
            equity_curve=[config.starting_equity],
            metrics=_empty_metrics(),
            leader_attribution=[],
            rebalance_log=[],
            config=_config_to_dict(config),
            n_leaders=0,
            n_trades_total=0,
            venues_used=[],
        )

    # Compute weights
    weights = _compute_weights(eligible, config)

    # Build per-leader equity curves
    leader_curves = []
    for ls in eligible:
        curve = ls.cumulative_equity(starting=config.starting_equity / len(eligible))
        leader_curves.append(curve)

    # Align to shortest
    min_len = min(len(c) for c in leader_curves)
    if min_len < 2:
        return CopyTradingBacktestResult(
            equity_curve=[config.starting_equity],
            metrics=_empty_metrics(),
            leader_attribution=[],
            rebalance_log=[],
            config=_config_to_dict(config),
            n_leaders=len(eligible),
            n_trades_total=sum(len(ls.trades) for ls in eligible),
            venues_used=sorted(set(ls.venue for ls in eligible)),
        )

    leader_curves = [c[:min_len] for c in leader_curves]

    # Compute returns
    n_periods = min_len - 1
    returns_matrix = np.zeros((n_periods, len(eligible)))
    for i, curve in enumerate(leader_curves):
        arr = np.array(curve)
        returns_matrix[:, i] = np.diff(arr) / np.maximum(arr[:-1], 1e-10)

    # Apply fee drag if enabled
    if config.fee_adjusted:
        for i, ls in enumerate(eligible):
            returns_matrix[:, i] -= ls.fee_rate / 252  # daily fee drag approx

    # Walk forward with rebalancing
    portfolio_equity = [config.starting_equity]
    current_weights = weights.copy()
    rebalance_log: list[dict[str, Any]] = []

    for t in range(n_periods):
        # Rebalance check
        if t > 0 and t % config.rebalance_every_n_trades == 0:
            old_weights = current_weights.copy()
            # Update weights based on recent performance
            lookback = min(t, 60)
            recent = returns_matrix[t - lookback:t]
            current_weights = _recompute_weights(recent, eligible, config)

            shift = float(np.sum(np.abs(current_weights - old_weights)))
            rebalance_log.append({
                "period": t,
                "old_weights": old_weights.tolist(),
                "new_weights": current_weights.tolist(),
                "weight_shift": round(shift, 6),
            })

        # Portfolio return
        port_ret = float(np.dot(current_weights, returns_matrix[t]))
        portfolio_equity.append(portfolio_equity[-1] * (1 + port_ret))

    equity_arr = np.array(portfolio_equity)
    port_returns = np.diff(equity_arr) / np.maximum(equity_arr[:-1], 1e-10)

    # Compute metrics
    metrics = _compute_metrics(equity_arr, port_returns)

    # Per-leader attribution
    attribution = _compute_leader_attribution(
        returns_matrix, current_weights, eligible, port_returns,
    )

    venues_used = sorted(set(ls.venue for ls in eligible))

    return CopyTradingBacktestResult(
        equity_curve=[round(float(e), 2) for e in equity_arr],
        metrics=metrics,
        leader_attribution=attribution,
        rebalance_log=rebalance_log,
        config=_config_to_dict(config),
        n_leaders=len(eligible),
        n_trades_total=sum(len(ls.trades) for ls in eligible),
        venues_used=venues_used,
    )


def _compute_weights(
    leaders: list[LeaderTradeStream],
    config: CopyTradingBacktestConfig,
) -> np.ndarray:
    """Compute initial portfolio weights."""
    n = len(leaders)
    if n == 0:
        return np.array([])

    if config.allocation_method == "equal_weight":
        return np.ones(n) / n

    if config.allocation_method == "quality_weighted":
        scores = np.array([ls.quality_score for ls in leaders])
        scores = np.maximum(scores, 1.0)
        w = scores / scores.sum()
        return _apply_venue_cap(w, leaders, config.max_venue_pct)

    # Default: edge_weighted (by quality + trade count)
    scores = np.array([
        ls.quality_score * np.log1p(len(ls.trades))
        for ls in leaders
    ])
    scores = np.maximum(scores, 1.0)
    w = scores / scores.sum()
    return _apply_venue_cap(w, leaders, config.max_venue_pct)


def _recompute_weights(
    recent_returns: np.ndarray,
    leaders: list[LeaderTradeStream],
    config: CopyTradingBacktestConfig,
) -> np.ndarray:
    """Recompute weights based on recent performance."""
    n = recent_returns.shape[1]
    if n == 0:
        return np.array([])

    # Use Sharpe-weighted allocation from recent returns
    means = np.mean(recent_returns, axis=0)
    stds = np.std(recent_returns, axis=0)
    stds = np.maximum(stds, 1e-10)
    sharpes = means / stds

    # Shift to positive, then normalize
    shifted = sharpes - sharpes.min() + 0.1
    w = shifted / shifted.sum()
    return _apply_venue_cap(w, leaders, config.max_venue_pct)


def _apply_venue_cap(
    weights: np.ndarray,
    leaders: list[LeaderTradeStream],
    max_venue_pct: float,
) -> np.ndarray:
    """Cap per-venue exposure and redistribute excess."""
    if max_venue_pct >= 1.0:
        return weights

    venues: dict[str, list[int]] = {}
    for i, ls in enumerate(leaders):
        venues.setdefault(ls.venue, []).append(i)

    w = weights.copy()
    for _pass in range(5):  # iterative redistribution
        excess = 0.0
        uncapped_indices: list[int] = []
        for venue, indices in venues.items():
            venue_total = sum(w[i] for i in indices)
            if venue_total > max_venue_pct:
                scale = max_venue_pct / venue_total
                for i in indices:
                    excess += w[i] * (1 - scale)
                    w[i] *= scale
            else:
                uncapped_indices.extend(indices)

        if excess > 1e-10 and uncapped_indices:
            uncapped_total = sum(w[i] for i in uncapped_indices)
            if uncapped_total > 1e-10:
                for i in uncapped_indices:
                    w[i] += excess * (w[i] / uncapped_total)

    # Renormalize
    total = w.sum()
    if total > 1e-10:
        w /= total
    return w


def _compute_metrics(equity: np.ndarray, returns: np.ndarray) -> dict[str, float]:
    """Compute backtest performance metrics."""
    if len(returns) == 0:
        return _empty_metrics()

    total_return = (equity[-1] - equity[0]) / equity[0] if equity[0] > 0 else 0

    # Drawdown
    peak = np.maximum.accumulate(equity)
    drawdown = (peak - equity) / np.maximum(peak, 1e-10)
    max_dd = float(np.max(drawdown))

    # Sharpe
    mean_ret = float(np.mean(returns))
    std_ret = float(np.std(returns))
    sharpe = mean_ret / std_ret * np.sqrt(252) if std_ret > 1e-10 else 0.0

    # Sortino
    downside = returns[returns < 0]
    ds_std = float(np.std(downside)) if len(downside) > 0 else 1e-10
    sortino = mean_ret / ds_std * np.sqrt(252) if ds_std > 1e-10 else 0.0

    # Calmar
    calmar = total_return / max_dd if max_dd > 1e-10 else 0.0

    # Win rate (of periods)
    win_rate = float(np.mean(returns > 0)) if len(returns) > 0 else 0.0

    return {
        "total_return_pct": round(total_return * 100, 4),
        "max_drawdown_pct": round(max_dd * 100, 4),
        "sharpe_ratio": round(float(sharpe), 4),
        "sortino_ratio": round(float(sortino), 4),
        "calmar_ratio": round(float(calmar), 4),
        "win_rate": round(win_rate, 4),
        "final_equity": round(float(equity[-1]), 2),
        "n_periods": len(returns),
    }


def _empty_metrics() -> dict[str, float]:
    return {
        "total_return_pct": 0.0,
        "max_drawdown_pct": 0.0,
        "sharpe_ratio": 0.0,
        "sortino_ratio": 0.0,
        "calmar_ratio": 0.0,
        "win_rate": 0.0,
        "final_equity": 0.0,
        "n_periods": 0,
    }


def _compute_leader_attribution(
    returns_matrix: np.ndarray,
    weights: np.ndarray,
    leaders: list[LeaderTradeStream],
    portfolio_returns: np.ndarray,
) -> list[dict[str, Any]]:
    """5-factor attribution per leader (simplified for backtest context)."""
    attribution = []
    total_port_pnl = float(np.sum(portfolio_returns))

    for i, ls in enumerate(leaders):
        leader_returns = returns_matrix[:, i]
        weighted_pnl = float(weights[i] * np.sum(leader_returns))

        # Standalone metrics
        mean_ret = float(np.mean(leader_returns))
        std_ret = float(np.std(leader_returns))
        standalone_sharpe = (
            mean_ret / std_ret * np.sqrt(252) if std_ret > 1e-10 else 0.0
        )

        # Factor decomposition (simplified)
        gross_pnl = float(np.sum(leader_returns))
        fee_drag = ls.fee_rate * len(leader_returns) / 252  # approx total fee drag
        timing = 0.0  # placeholder — would need tick-level data
        correlation_cost = 0.0
        if returns_matrix.shape[1] > 1:
            # Estimate correlation cost as pairwise correlation drag
            other_mask = np.ones(returns_matrix.shape[1], dtype=bool)
            other_mask[i] = False
            other_returns = returns_matrix[:, other_mask]
            if other_returns.shape[1] > 0:
                avg_other = np.mean(other_returns, axis=1)
                corr = float(np.corrcoef(leader_returns, avg_other)[0, 1])
                if not np.isnan(corr):
                    correlation_cost = max(0, corr * std_ret * weights[i])

        leader_alpha = gross_pnl - fee_drag - timing - correlation_cost

        attribution.append({
            "address": ls.address,
            "venue": ls.venue,
            "weight": round(float(weights[i]), 4),
            "pnl_contribution": round(weighted_pnl, 6),
            "pnl_contribution_pct": round(
                weighted_pnl / total_port_pnl * 100
                if abs(total_port_pnl) > 1e-10 else 0.0, 2
            ),
            "standalone_sharpe": round(float(standalone_sharpe), 4),
            "factors": {
                "leader_alpha": round(leader_alpha, 6),
                "fee_drag": round(-fee_drag, 6),
                "timing_slippage": round(timing, 6),
                "correlation_cost": round(-correlation_cost, 6),
            },
            "quality_score": ls.quality_score,
            "n_trades": len(ls.trades),
        })

    return attribution


def _config_to_dict(config: CopyTradingBacktestConfig) -> dict[str, Any]:
    return {
        "starting_equity": config.starting_equity,
        "rebalance_every_n_trades": config.rebalance_every_n_trades,
        "min_quality": config.min_quality,
        "min_trades_per_leader": config.min_trades_per_leader,
        "max_venue_pct": config.max_venue_pct,
        "fee_adjusted": config.fee_adjusted,
        "allocation_method": config.allocation_method,
    }
