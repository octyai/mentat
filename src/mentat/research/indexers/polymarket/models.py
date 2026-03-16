"""Polymarket research data models for trades, markets, and blockchain trades.

Ported from PMA src/indexers/polymarket/models.py + blockchain.py (MIT license).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class Market:
    """A Polymarket market record."""

    id: str
    condition_id: str
    question: str
    slug: str
    outcomes: str
    outcome_prices: str
    clob_token_ids: str
    volume: float
    liquidity: float
    active: bool
    closed: bool
    end_date: datetime | None
    created_at: datetime | None
    market_maker_address: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Market:
        def parse_time(val: str | None) -> datetime | None:
            if not val:
                return None
            try:
                val = val.replace("Z", "+00:00")
                return datetime.fromisoformat(val)
            except (ValueError, TypeError):
                return None

        return cls(
            id=data.get("id", ""),
            condition_id=data.get("conditionId", ""),
            question=data.get("question", ""),
            slug=data.get("slug", ""),
            outcomes=str(data.get("outcomes", "[]")),
            outcome_prices=str(data.get("outcomePrices", "[]")),
            clob_token_ids=str(data.get("clobTokenIds", "[]")),
            volume=float(data.get("volume", 0) or 0),
            liquidity=float(data.get("liquidity", 0) or 0),
            active=data.get("active", False),
            closed=data.get("closed", False),
            end_date=parse_time(data.get("endDate")),
            created_at=parse_time(data.get("createdAt")),
            market_maker_address=data.get("marketMakerAddress"),
        )


@dataclass
class Trade:
    """A Polymarket API trade record."""

    condition_id: str
    asset: str
    side: str  # "BUY" or "SELL"
    size: float
    price: float  # 0-1
    timestamp: int  # Unix seconds
    outcome: str
    outcome_index: int
    transaction_hash: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Trade:
        return cls(
            condition_id=data.get("conditionId", data.get("market", "")),
            asset=data.get("asset", ""),
            side=data.get("side", ""),
            size=float(data.get("size", 0) or 0),
            price=float(data.get("price", 0) or 0),
            timestamp=int(data.get("timestamp", 0) or 0),
            outcome=data.get("outcome", ""),
            outcome_index=int(data.get("outcomeIndex", 0) or 0),
            transaction_hash=data.get("transactionHash", ""),
        )


@dataclass
class BlockchainTrade:
    """A trade decoded from the Polygon blockchain."""

    block_number: int
    transaction_hash: str
    log_index: int
    order_hash: str
    maker: str
    taker: str
    maker_asset_id: int
    taker_asset_id: int
    maker_amount: int  # smallest units (6 decimals for USDC)
    taker_amount: int
    fee: int
    timestamp: int | None = None

    @property
    def is_buy(self) -> bool:
        """True if maker is providing USDC (buying outcome tokens)."""
        return self.maker_asset_id == 0

    @property
    def price(self) -> float:
        """Calculate price in USDC per token."""
        if self.is_buy:
            if self.taker_amount > 0:
                return self.maker_amount / self.taker_amount
        else:
            if self.maker_amount > 0:
                return self.taker_amount / self.maker_amount
        return 0.0

    @property
    def size(self) -> float:
        """Number of tokens traded (in token units, 6 decimals)."""
        if self.is_buy:
            return self.taker_amount / 1e6
        return self.maker_amount / 1e6

    @property
    def side(self) -> str:
        """BUY or SELL from taker's perspective."""
        return "BUY" if self.is_buy else "SELL"

    @property
    def condition_id(self) -> str:
        """Get condition ID from asset ID."""
        asset_id = self.taker_asset_id if self.is_buy else self.maker_asset_id
        if asset_id == 0:
            return ""
        return hex(asset_id)


@dataclass
class FPMMTrade:
    """A trade from a Fixed Product Market Maker (legacy Polymarket)."""

    block_number: int
    transaction_hash: str
    log_index: int
    fpmm_address: str
    trader: str
    amount: int
    fee_amount: int
    outcome_index: int
    outcome_tokens: int
    is_buy: bool
    timestamp: int | None = None

    @property
    def price(self) -> float:
        if self.outcome_tokens > 0:
            return self.amount / self.outcome_tokens
        return 0.0

    @property
    def size(self) -> float:
        return self.outcome_tokens / 1e18

    @property
    def volume(self) -> float:
        return self.amount / 1e6
