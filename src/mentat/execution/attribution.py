# Execution quality attribution: decompose settled PnL into 5 orthogonal factors.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TradeAttribution:
    """PnL decomposition for a single settled trade."""

    trade_id: str
    leader_address: str
    venue: str
    realized_pnl: float
    leader_alpha: float
    timing_slippage: float
    fee_drag: float
    regime_mismatch: float
    correlation_cost: float  # residual
    attribution_ts: str
    regime_at_trade: str | None = None
    regime_at_training: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "trade_id": self.trade_id,
            "leader_address": self.leader_address,
            "venue": self.venue,
            "realized_pnl": self.realized_pnl,
            "leader_alpha": self.leader_alpha,
            "timing_slippage": self.timing_slippage,
            "fee_drag": self.fee_drag,
            "regime_mismatch": self.regime_mismatch,
            "correlation_cost": self.correlation_cost,
            "attribution_ts": self.attribution_ts,
            "regime_at_trade": self.regime_at_trade,
            "regime_at_training": self.regime_at_training,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TradeAttribution:
        return cls(
            trade_id=data["trade_id"],
            leader_address=data.get("leader_address", ""),
            venue=data.get("venue", ""),
            realized_pnl=float(data.get("realized_pnl", 0)),
            leader_alpha=float(data.get("leader_alpha", 0)),
            timing_slippage=float(data.get("timing_slippage", 0)),
            fee_drag=float(data.get("fee_drag", 0)),
            regime_mismatch=float(data.get("regime_mismatch", 0)),
            correlation_cost=float(data.get("correlation_cost", 0)),
            attribution_ts=data.get("attribution_ts", _now_iso()),
            regime_at_trade=data.get("regime_at_trade"),
            regime_at_training=data.get("regime_at_training"),
        )


@dataclass
class LeaderAttribution:
    """Aggregated attribution for a leader over a time window."""

    leader_address: str
    window_start_ms: int
    window_end_ms: int
    n_trades: int
    total_pnl: float
    total_alpha: float
    total_slippage: float
    total_fee_drag: float
    total_regime_mismatch: float
    total_correlation_cost: float
    alpha_pct: float
    slippage_pct: float
    fee_drag_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "leader_address": self.leader_address,
            "window_start_ms": self.window_start_ms,
            "window_end_ms": self.window_end_ms,
            "n_trades": self.n_trades,
            "total_pnl": self.total_pnl,
            "total_alpha": self.total_alpha,
            "total_slippage": self.total_slippage,
            "total_fee_drag": self.total_fee_drag,
            "total_regime_mismatch": self.total_regime_mismatch,
            "total_correlation_cost": self.total_correlation_cost,
            "alpha_pct": self.alpha_pct,
            "slippage_pct": self.slippage_pct,
            "fee_drag_pct": self.fee_drag_pct,
        }


@dataclass
class PortfolioAttribution:
    """Portfolio-level attribution across all leaders."""

    window_start_ms: int
    window_end_ms: int
    n_leaders: int
    n_trades: int
    total_pnl: float
    total_alpha: float
    total_slippage: float
    total_fee_drag: float
    total_regime_mismatch: float
    total_correlation_cost: float
    per_leader: list[LeaderAttribution] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "window_start_ms": self.window_start_ms,
            "window_end_ms": self.window_end_ms,
            "n_leaders": self.n_leaders,
            "n_trades": self.n_trades,
            "total_pnl": self.total_pnl,
            "total_alpha": self.total_alpha,
            "total_slippage": self.total_slippage,
            "total_fee_drag": self.total_fee_drag,
            "total_regime_mismatch": self.total_regime_mismatch,
            "total_correlation_cost": self.total_correlation_cost,
            "per_leader": [la.to_dict() for la in self.per_leader],
        }


def _side_sign(side: str) -> float:
    """Return +1 for buy, -1 for sell."""
    return 1.0 if side.lower() == "buy" else -1.0


def compute_trade_attribution(
    trade: dict[str, Any],
    fair_value_at_signal: float | None = None,
    regime_at_trade: str | None = None,
    regime_at_training: str | None = None,
    leader_address: str = "",
) -> TradeAttribution:
    """Compute 5-factor PnL attribution for a single settled trade.

    Factors:
    1. Leader alpha: edge from signal quality (settlement vs fair value)
    2. Timing slippage: cost of execution delay (fill vs signal price)
    3. Fee drag: direct fee cost
    4. Regime mismatch: penalty when trading in wrong regime (0 if regimes match)
    5. Correlation cost: residual (guarantees sum = realized_pnl)

    Args:
        trade: ExecutionResult dict with price, fee, settlement_price, realized_pnl, etc.
        fair_value_at_signal: Fair value at the time the signal fired. None = unknown.
        regime_at_trade: Volatility regime at trade time.
        regime_at_training: Regime the model was trained under.
        leader_address: Leader wallet address.

    Returns:
        TradeAttribution with balanced factors.
    """
    realized_pnl = float(trade.get("realized_pnl", 0))
    fill_price = float(trade.get("price", 0))
    settlement_price = trade.get("settlement_price")
    fee = float(trade.get("fee", 0))
    size = float(trade.get("size", 1))
    side = str(trade.get("side", "buy"))
    venue = str(trade.get("venue", ""))
    trade_id = str(trade.get("trade_id", ""))
    sign = _side_sign(side)

    # 1. Fee drag: always negative (cost)
    fee_drag = -abs(fee)

    # 2. Timing slippage
    if fair_value_at_signal is not None and settlement_price is not None:
        # Slippage = difference between fill price and signal price
        # If buy: paying more than fair_value is bad → negative slippage
        timing_slippage = sign * (fair_value_at_signal - fill_price) * size
    else:
        timing_slippage = 0.0

    # 3. Leader alpha
    if fair_value_at_signal is not None and settlement_price is not None:
        # Alpha = value from correct prediction direction
        leader_alpha = sign * (float(settlement_price) - fair_value_at_signal) * size
    else:
        # No fair value: alpha absorbs PnL minus fees
        leader_alpha = realized_pnl - fee_drag

    # 4. Regime mismatch
    if regime_at_trade is not None and regime_at_training is not None:
        if regime_at_trade.lower() != regime_at_training.lower():
            # Penalize: estimate mismatch as fraction of PnL deviation
            # Simple heuristic: 20% of negative PnL attributed to regime mismatch
            if realized_pnl < 0:
                regime_mismatch = 0.20 * realized_pnl
            else:
                regime_mismatch = 0.0
        else:
            regime_mismatch = 0.0
    else:
        regime_mismatch = 0.0

    # Adjust alpha if regime mismatch is nonzero
    if regime_mismatch != 0.0 and fair_value_at_signal is None:
        leader_alpha -= regime_mismatch

    # 5. Correlation cost: residual to guarantee balance
    correlation_cost = realized_pnl - (leader_alpha + timing_slippage + fee_drag + regime_mismatch)

    # Prometheus counter
    try:
        from mentat.api.prometheus import ATTRIBUTION_COMPUTED
        ATTRIBUTION_COMPUTED.inc()
    except Exception:
        pass

    attribution = TradeAttribution(
        trade_id=trade_id,
        leader_address=leader_address,
        venue=venue,
        realized_pnl=realized_pnl,
        leader_alpha=round(leader_alpha, 8),
        timing_slippage=round(timing_slippage, 8),
        fee_drag=round(fee_drag, 8),
        regime_mismatch=round(regime_mismatch, 8),
        correlation_cost=round(correlation_cost, 8),
        attribution_ts=_now_iso(),
        regime_at_trade=regime_at_trade,
        regime_at_training=regime_at_training,
    )

    logger.debug(
        "attribution: trade=%s pnl=%.4f alpha=%.4f slip=%.4f fee=%.4f regime=%.4f corr=%.4f",
        trade_id, realized_pnl, leader_alpha, timing_slippage,
        fee_drag, regime_mismatch, correlation_cost,
    )

    return attribution


def _pct_of(part: float, total: float) -> float:
    """Safe percentage calculation."""
    if abs(total) < 1e-12:
        return 0.0
    return round(part / total * 100, 2)


def compute_leader_attribution(
    attributions: list[TradeAttribution],
    leader_address: str,
) -> LeaderAttribution:
    """Aggregate per-trade attributions for a single leader.

    Args:
        attributions: List of TradeAttribution for this leader.
        leader_address: Leader wallet address.

    Returns:
        LeaderAttribution with sums and percentages.
    """
    if not attributions:
        return LeaderAttribution(
            leader_address=leader_address,
            window_start_ms=0,
            window_end_ms=0,
            n_trades=0,
            total_pnl=0.0,
            total_alpha=0.0,
            total_slippage=0.0,
            total_fee_drag=0.0,
            total_regime_mismatch=0.0,
            total_correlation_cost=0.0,
            alpha_pct=0.0,
            slippage_pct=0.0,
            fee_drag_pct=0.0,
        )

    total_pnl = sum(a.realized_pnl for a in attributions)
    total_alpha = sum(a.leader_alpha for a in attributions)
    total_slippage = sum(a.timing_slippage for a in attributions)
    total_fee_drag = sum(a.fee_drag for a in attributions)
    total_regime = sum(a.regime_mismatch for a in attributions)
    total_corr = sum(a.correlation_cost for a in attributions)

    return LeaderAttribution(
        leader_address=leader_address,
        window_start_ms=0,  # caller sets from DB query
        window_end_ms=0,
        n_trades=len(attributions),
        total_pnl=round(total_pnl, 8),
        total_alpha=round(total_alpha, 8),
        total_slippage=round(total_slippage, 8),
        total_fee_drag=round(total_fee_drag, 8),
        total_regime_mismatch=round(total_regime, 8),
        total_correlation_cost=round(total_corr, 8),
        alpha_pct=_pct_of(total_alpha, total_pnl),
        slippage_pct=_pct_of(total_slippage, total_pnl),
        fee_drag_pct=_pct_of(total_fee_drag, total_pnl),
    )


def compute_portfolio_attribution(
    per_leader: list[LeaderAttribution],
    window_start_ms: int = 0,
    window_end_ms: int = 0,
) -> PortfolioAttribution:
    """Compute portfolio-level attribution from leader-level attributions.

    Args:
        per_leader: List of LeaderAttribution across all leaders.
        window_start_ms: Start of the attribution window.
        window_end_ms: End of the attribution window.

    Returns:
        PortfolioAttribution with aggregated totals.
    """
    return PortfolioAttribution(
        window_start_ms=window_start_ms,
        window_end_ms=window_end_ms,
        n_leaders=len(per_leader),
        n_trades=sum(la.n_trades for la in per_leader),
        total_pnl=round(sum(la.total_pnl for la in per_leader), 8),
        total_alpha=round(sum(la.total_alpha for la in per_leader), 8),
        total_slippage=round(sum(la.total_slippage for la in per_leader), 8),
        total_fee_drag=round(sum(la.total_fee_drag for la in per_leader), 8),
        total_regime_mismatch=round(sum(la.total_regime_mismatch for la in per_leader), 8),
        total_correlation_cost=round(sum(la.total_correlation_cost for la in per_leader), 8),
        per_leader=per_leader,
    )
