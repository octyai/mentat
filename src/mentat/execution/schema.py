# Execution result and prediction record schemas — contract Crank POSTs.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ExecutionResult:
    """A single trade execution result from Crank.

    This is the contract Crank POSTs after each fill.
    """
    trade_id: str
    strategy_id: str
    model_id: str
    venue: str  # "polymarket" | "kalshi"
    side: str  # "buy" | "sell"
    price: float
    size: float
    fee: float
    timestamp_ms: int
    market_id: str = ""
    slippage_ticks: float = 0.0
    latency_ms: float = 0.0
    # Optional: set by Crank when event settles
    settled: bool = False
    settlement_price: float | None = None
    realized_pnl: float | None = None
    # Prediction context
    model_predicted_score: float | None = None
    signal_ts_ms: int | None = None
    # Attribution context
    leader_address: str = ""  # Leader wallet address (for copy-trading attribution)
    regime_label: str | None = None  # Volatility regime at trade time

    def to_dict(self) -> dict[str, Any]:
        return {
            "trade_id": self.trade_id,
            "strategy_id": self.strategy_id,
            "model_id": self.model_id,
            "venue": self.venue,
            "side": self.side,
            "price": self.price,
            "size": self.size,
            "fee": self.fee,
            "timestamp_ms": self.timestamp_ms,
            "market_id": self.market_id,
            "slippage_ticks": self.slippage_ticks,
            "latency_ms": self.latency_ms,
            "settled": self.settled,
            "settlement_price": self.settlement_price,
            "realized_pnl": self.realized_pnl,
            "model_predicted_score": self.model_predicted_score,
            "signal_ts_ms": self.signal_ts_ms,
            "leader_address": self.leader_address,
            "regime_label": self.regime_label,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExecutionResult:
        return cls(
            trade_id=data["trade_id"],
            strategy_id=data.get("strategy_id", ""),
            model_id=data.get("model_id", ""),
            venue=data.get("venue", ""),
            side=data.get("side", "buy"),
            price=float(data.get("price", 0)),
            size=float(data.get("size", 0)),
            fee=float(data.get("fee", 0)),
            timestamp_ms=int(data.get("timestamp_ms", 0)),
            market_id=data.get("market_id", ""),
            slippage_ticks=float(data.get("slippage_ticks", data.get("slippage_bps", 0))),
            latency_ms=float(data.get("latency_ms", 0)),
            settled=bool(data.get("settled", False)),
            settlement_price=data.get("settlement_price"),
            realized_pnl=data.get("realized_pnl"),
            model_predicted_score=data.get("model_predicted_score"),
            signal_ts_ms=data.get("signal_ts_ms"),
            leader_address=data.get("leader_address", ""),
            regime_label=data.get("regime_label"),
        )


@dataclass
class PredictionRecord:
    """A model prediction record for tracking accuracy.

    Captures what the model predicted vs what actually happened.
    """
    prediction_id: str
    trade_id: str
    strategy_id: str
    model_id: str
    predicted_score: float
    predicted_direction: str  # "buy" | "sell" | "hold"
    actual_direction: str | None = None  # filled when settled
    actual_pnl: float | None = None
    correct: bool | None = None  # filled when settled
    created_at: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "prediction_id": self.prediction_id,
            "trade_id": self.trade_id,
            "strategy_id": self.strategy_id,
            "model_id": self.model_id,
            "predicted_score": self.predicted_score,
            "predicted_direction": self.predicted_direction,
            "actual_direction": self.actual_direction,
            "actual_pnl": self.actual_pnl,
            "correct": self.correct,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PredictionRecord:
        return cls(
            prediction_id=data["prediction_id"],
            trade_id=data["trade_id"],
            strategy_id=data.get("strategy_id", ""),
            model_id=data.get("model_id", ""),
            predicted_score=float(data.get("predicted_score", 0)),
            predicted_direction=data.get("predicted_direction", "hold"),
            actual_direction=data.get("actual_direction"),
            actual_pnl=data.get("actual_pnl"),
            correct=data.get("correct"),
            created_at=data.get("created_at", _now_iso()),
        )
