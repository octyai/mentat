# Venue types: fee schedules, config, and normalized trade format.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FeeSchedule:
    """Fee structure for a prediction market venue."""
    maker_fee: float = 0.0
    taker_fee: float = 0.02
    settlement_fee: float = 0.0
    withdrawal_fee: float = 0.0

    def effective_fee(self) -> float:
        """Effective per-trade fee rate for edge calculations."""
        return self.taker_fee + self.settlement_fee

    def to_dict(self) -> dict[str, Any]:
        return {
            "maker_fee": self.maker_fee,
            "taker_fee": self.taker_fee,
            "settlement_fee": self.settlement_fee,
            "withdrawal_fee": self.withdrawal_fee,
            "effective_fee": self.effective_fee(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeeSchedule:
        return cls(
            maker_fee=data.get("maker_fee", 0.0),
            taker_fee=data.get("taker_fee", 0.02),
            settlement_fee=data.get("settlement_fee", 0.0),
            withdrawal_fee=data.get("withdrawal_fee", 0.0),
        )


@dataclass
class VenueConfig:
    """Configuration for a prediction market venue adapter."""
    venue_name: str
    base_url: str = ""
    api_key: str | None = None
    fee_schedule: FeeSchedule = field(default_factory=FeeSchedule)
    rate_limit_rpm: int = 60
    timeout_seconds: float = 30.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue_name": self.venue_name,
            "base_url": self.base_url,
            "fee_schedule": self.fee_schedule.to_dict(),
            "rate_limit_rpm": self.rate_limit_rpm,
            "timeout_seconds": self.timeout_seconds,
            "extra": self.extra,
        }


@dataclass
class NormalizedTrade:
    """Venue-agnostic normalized trade record."""
    event_ts_ms: int
    side: str  # "buy" or "sell"
    price: float
    size: float
    market_id: str = ""
    venue: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_ts_ms": self.event_ts_ms,
            "side": self.side,
            "price": self.price,
            "size": self.size,
            "market_id": self.market_id,
            "venue": self.venue,
        }


@dataclass
class NormalizedMarket:
    """Venue-agnostic normalized market record for calibration and resolution studies."""
    market_id: str
    venue: str
    title: str = ""
    status: str = ""  # "active", "closed", "finalized"
    result: str = ""  # "yes", "no", "" (unresolved)
    volume: float = 0.0
    open_interest: float = 0.0
    last_price: float | None = None  # 0-1 range
    created_ts_ms: int | None = None
    closed_ts_ms: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "market_id": self.market_id,
            "venue": self.venue,
            "title": self.title,
            "status": self.status,
            "result": self.result,
            "volume": self.volume,
            "open_interest": self.open_interest,
            "last_price": self.last_price,
            "created_ts_ms": self.created_ts_ms,
            "closed_ts_ms": self.closed_ts_ms,
        }
