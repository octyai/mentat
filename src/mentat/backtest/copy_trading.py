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
    temporal_arb_class: str = "robust"  # "robust" | "copyable" | "latency_arb"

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
    max_weight_per_leader: float = 0.15
    fee_adjusted: bool = True
    include_slippage: bool = True
    allocation_method: str = "edge_weighted"  # "equal_weight" | "edge_weighted" | "quality_weighted"

    # -- Execution friction modeling --
    # All default to off/zero for backward compatibility; opt-in for realistic simulation.
    gate_rejection_rate: float = 0.0
    """Fraction of signals rejected by execution gates (0.0-1.0). 0.25 is realistic."""

    latency_decay_enabled: bool = False
    """Apply temporal-arbitrage edge decay per leader's temporal_arb_class."""

    regime_sizing_enabled: bool = False
    """Vary effective position sizing by inferred volatility regime."""

    drawdown_throttle_enabled: bool = False
    """Reduce position sizes when portfolio is in drawdown."""

    drawdown_threshold_pct: float = 0.05
    """Drawdown level (fraction) where throttle begins."""

    drawdown_floor_pct: float = 0.10
    """Minimum sizing as fraction of normal at max drawdown."""

    drawdown_max_pct: float = 0.30
    """Drawdown level (fraction) at which sizing hits the floor."""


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

    # Apply slippage estimate if enabled (0.5% annualized for prediction markets)
    if config.include_slippage:
        slippage_daily = 0.005 / 252
        for i in range(len(eligible)):
            returns_matrix[:, i] -= slippage_daily

    # -- Friction: gate rejection (zero out rejected signals) --
    if config.gate_rejection_rate > 0:
        rng = np.random.RandomState(42)  # deterministic for reproducibility
        rejection_mask = rng.random(returns_matrix.shape) < config.gate_rejection_rate
        returns_matrix[rejection_mask] = 0.0

    # -- Friction: temporal arbitrage edge decay --
    if config.latency_decay_enabled:
        _DECAY_MULT = {"robust": 1.0, "copyable": 0.70, "latency_arb": 0.20}
        for i, ls in enumerate(eligible):
            mult = _DECAY_MULT.get(ls.temporal_arb_class, 1.0)
            if mult < 1.0:
                returns_matrix[:, i] *= mult

    # -- Friction: pre-compute rolling volatility for regime sizing --
    regime_multipliers: np.ndarray | None = None
    if config.regime_sizing_enabled:
        # Per-period regime multiplier based on recent portfolio volatility
        regime_multipliers = np.ones(n_periods)
        vol_lookback = 20
        for t in range(n_periods):
            if t < vol_lookback:
                continue
            recent_port = returns_matrix[t - vol_lookback:t] @ weights
            vol = float(np.std(recent_port))
            # Long-run average vol (expanding window)
            all_port = returns_matrix[:t] @ weights
            avg_vol = float(np.std(all_port)) if t > 1 else vol
            if avg_vol < 1e-12:
                continue
            vol_ratio = vol / avg_vol
            if vol_ratio > 1.5:
                regime_multipliers[t] = 0.50   # volatile — halve exposure
            elif vol_ratio < 0.5:
                regime_multipliers[t] = 1.10   # calm — slightly increase
            else:
                regime_multipliers[t] = 1.00   # normal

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

        # Effective weights for this period (start from allocation weights)
        effective_weights = current_weights.copy()

        # -- Friction: regime sizing multiplier --
        # Scales total portfolio exposure; does NOT renormalize so that
        # volatile regimes hold partial cash (weights sum < 1).
        if regime_multipliers is not None:
            effective_weights = effective_weights * regime_multipliers[t]

        # -- Friction: drawdown throttle --
        if config.drawdown_throttle_enabled:
            peak_equity = max(portfolio_equity)
            current_equity = portfolio_equity[-1]
            if peak_equity > 1e-10:
                dd_pct = (peak_equity - current_equity) / peak_equity
                if dd_pct > config.drawdown_threshold_pct:
                    # Linear interpolation: at threshold → 1.0, at max → floor
                    dd_range = config.drawdown_max_pct - config.drawdown_threshold_pct
                    if dd_range > 1e-10:
                        scale = 1.0 - (dd_pct - config.drawdown_threshold_pct) / dd_range * (1.0 - config.drawdown_floor_pct)
                        scale = max(config.drawdown_floor_pct, min(1.0, scale))
                    else:
                        scale = config.drawdown_floor_pct
                    effective_weights = effective_weights * scale
                    # Do NOT renormalize — reduced sizing means partial cash

        # Portfolio return
        port_ret = float(np.dot(effective_weights, returns_matrix[t]))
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
        w = np.ones(n) / n
        w = _apply_venue_cap(w, leaders, config.max_venue_pct)
        return _apply_leader_cap(w, config.max_weight_per_leader)

    if config.allocation_method == "quality_weighted":
        scores = np.array([ls.quality_score for ls in leaders])
        scores = np.maximum(scores, 1.0)
        w = scores / scores.sum()
        w = _apply_venue_cap(w, leaders, config.max_venue_pct)
        return _apply_leader_cap(w, config.max_weight_per_leader)

    # Default: edge_weighted (by quality + trade count)
    scores = np.array([
        ls.quality_score * np.log1p(len(ls.trades))
        for ls in leaders
    ])
    scores = np.maximum(scores, 1.0)
    w = scores / scores.sum()
    w = _apply_venue_cap(w, leaders, config.max_venue_pct)
    return _apply_leader_cap(w, config.max_weight_per_leader)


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
    w = _apply_venue_cap(w, leaders, config.max_venue_pct)
    return _apply_leader_cap(w, config.max_weight_per_leader)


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


def _apply_leader_cap(
    weights: np.ndarray,
    max_weight: float,
) -> np.ndarray:
    """Cap any single leader's weight at max_weight and redistribute excess.

    Uses iterative redistribution identical in spirit to _apply_venue_cap:
    excess from capped leaders flows proportionally to uncapped leaders.
    """
    if max_weight >= 1.0:
        return weights

    w = weights.copy()
    for _pass in range(10):  # iterative redistribution
        excess = 0.0
        uncapped_indices: list[int] = []
        for i in range(len(w)):
            if w[i] > max_weight:
                excess += w[i] - max_weight
                w[i] = max_weight
            else:
                uncapped_indices.append(i)

        if excess < 1e-10 or not uncapped_indices:
            break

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

    # Annualized return (assuming daily periods)
    n_years = len(returns) / 252
    annualized = (1 + total_return) ** (1 / n_years) - 1 if n_years > 0 else 0.0

    return {
        "total_return_pct": round(total_return * 100, 4),
        "annualized_return_pct": round(annualized * 100, 4),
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
        "annualized_return_pct": 0.0,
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

        # Per-leader win rate (fraction of positive-return periods)
        n_total = len(leader_returns)
        n_wins = int(np.sum(leader_returns > 0))
        leader_win_rate = n_wins / n_total if n_total > 0 else 0.0

        # Weight-adjust all factors so they contribute to weighted_pnl
        w = float(weights[i])
        alpha_weighted = leader_alpha * w
        fee_weighted = -fee_drag * w
        timing_weighted = timing * w
        corr_weighted = -correlation_cost * w
        # Residual "other" guarantees decomposition sums exactly to weighted_pnl
        other_weighted = weighted_pnl - (alpha_weighted + fee_weighted + timing_weighted + corr_weighted)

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
            "win_rate": round(leader_win_rate, 4),
            "winning_periods": n_wins,
            "losing_periods": n_total - n_wins,
            "factors": {
                "leader_alpha": round(alpha_weighted, 6),
                "fee_drag": round(fee_weighted, 6),
                "timing_slippage": round(timing_weighted, 6),
                "correlation_cost": round(corr_weighted, 6),
                "other": round(other_weighted, 6),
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
        "max_weight_per_leader": config.max_weight_per_leader,
        "fee_adjusted": config.fee_adjusted,
        "include_slippage": config.include_slippage,
        "allocation_method": config.allocation_method,
        "gate_rejection_rate": config.gate_rejection_rate,
        "latency_decay_enabled": config.latency_decay_enabled,
        "regime_sizing_enabled": config.regime_sizing_enabled,
        "drawdown_throttle_enabled": config.drawdown_throttle_enabled,
        "drawdown_threshold_pct": config.drawdown_threshold_pct,
        "drawdown_floor_pct": config.drawdown_floor_pct,
        "drawdown_max_pct": config.drawdown_max_pct,
    }
