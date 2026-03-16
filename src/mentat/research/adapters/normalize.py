"""Adapter layer: convert PMA research models to mentat NormalizedTrade/NormalizedMarket.

This is the thin bridge between the research module's data models and
mentat's venue-agnostic types. All conversions are straightforward and
map cleanly to existing logic in venues/kalshi.py:normalize_kalshi_trades().
"""

from __future__ import annotations

from typing import Any

from mentat.venues.types import NormalizedMarket, NormalizedTrade

from mentat.research.indexers.kalshi import models as kalshi_models
from mentat.research.indexers.polymarket import models as poly_models


# --- Kalshi ---

def normalize_kalshi_trade(trade: kalshi_models.Trade) -> NormalizedTrade:
    """Convert a Kalshi research Trade to NormalizedTrade.

    Price: cents (1-99) -> 0-1 range.
    Side: taker_side "yes"/"no" -> "buy"/"sell".
    Timestamp: datetime -> milliseconds since epoch.
    """
    ts_ms = int(trade.created_time.timestamp() * 1000)

    if trade.taker_side == "yes":
        price = trade.yes_price / 100.0
        side = "buy"
    else:
        price = trade.no_price / 100.0
        side = "sell"

    return NormalizedTrade(
        event_ts_ms=ts_ms,
        side=side,
        price=price,
        size=float(trade.count),
        market_id=trade.ticker,
        venue="kalshi",
        raw={
            "trade_id": trade.trade_id,
            "yes_price": trade.yes_price,
            "no_price": trade.no_price,
            "taker_side": trade.taker_side,
        },
    )


def normalize_kalshi_trades(trades: list[kalshi_models.Trade]) -> list[NormalizedTrade]:
    return [normalize_kalshi_trade(t) for t in trades]


def normalize_kalshi_market(market: kalshi_models.Market) -> NormalizedMarket:
    """Convert a Kalshi research Market to NormalizedMarket."""
    created_ts_ms = (
        int(market.created_time.timestamp() * 1000)
        if market.created_time is not None
        else None
    )
    closed_ts_ms = (
        int(market.close_time.timestamp() * 1000)
        if market.close_time is not None
        else None
    )
    last_price = market.last_price / 100.0 if market.last_price is not None else None

    return NormalizedMarket(
        market_id=market.ticker,
        venue="kalshi",
        title=market.title,
        status=market.status,
        result=market.result,
        volume=float(market.volume),
        open_interest=float(market.open_interest),
        last_price=last_price,
        created_ts_ms=created_ts_ms,
        closed_ts_ms=closed_ts_ms,
        raw={
            "event_ticker": market.event_ticker,
            "market_type": market.market_type,
            "yes_bid": market.yes_bid,
            "yes_ask": market.yes_ask,
            "volume_24h": market.volume_24h,
        },
    )


def normalize_kalshi_markets(markets: list[kalshi_models.Market]) -> list[NormalizedMarket]:
    return [normalize_kalshi_market(m) for m in markets]


# --- Polymarket API ---

def normalize_polymarket_trade(trade: poly_models.Trade) -> NormalizedTrade:
    """Convert a Polymarket API Trade to NormalizedTrade.

    Price: already 0-1. Side: "BUY"/"SELL" -> "buy"/"sell".
    Timestamp: unix seconds -> milliseconds.
    """
    return NormalizedTrade(
        event_ts_ms=trade.timestamp * 1000,
        side=trade.side.lower(),
        price=trade.price,
        size=trade.size,
        market_id=trade.condition_id,
        venue="polymarket",
        raw={
            "asset": trade.asset,
            "outcome": trade.outcome,
            "outcome_index": trade.outcome_index,
            "transaction_hash": trade.transaction_hash,
        },
    )


def normalize_polymarket_trades(trades: list[poly_models.Trade]) -> list[NormalizedTrade]:
    return [normalize_polymarket_trade(t) for t in trades]


def normalize_polymarket_market(market: poly_models.Market) -> NormalizedMarket:
    """Convert a Polymarket research Market to NormalizedMarket."""
    created_ts_ms = (
        int(market.created_at.timestamp() * 1000)
        if market.created_at is not None
        else None
    )
    closed_ts_ms = (
        int(market.end_date.timestamp() * 1000)
        if market.end_date is not None
        else None
    )

    status = "closed" if market.closed else ("active" if market.active else "")

    return NormalizedMarket(
        market_id=market.condition_id or market.id,
        venue="polymarket",
        title=market.question,
        status=status,
        result="",  # Polymarket API doesn't expose result in market data
        volume=market.volume,
        open_interest=0.0,
        last_price=None,
        created_ts_ms=created_ts_ms,
        closed_ts_ms=closed_ts_ms,
        raw={
            "id": market.id,
            "slug": market.slug,
            "outcomes": market.outcomes,
            "outcome_prices": market.outcome_prices,
            "liquidity": market.liquidity,
        },
    )


def normalize_polymarket_markets(markets: list[poly_models.Market]) -> list[NormalizedMarket]:
    return [normalize_polymarket_market(m) for m in markets]


# --- Blockchain trades ---

def normalize_blockchain_trade(trade: poly_models.BlockchainTrade) -> NormalizedTrade:
    """Convert a Polygon blockchain trade to NormalizedTrade.

    Timestamp: block timestamp (unix seconds) -> milliseconds. May be None.
    """
    ts_ms = trade.timestamp * 1000 if trade.timestamp is not None else 0

    return NormalizedTrade(
        event_ts_ms=ts_ms,
        side=trade.side.lower(),
        price=trade.price,
        size=trade.size,
        market_id=trade.condition_id,
        venue="polymarket",
        raw={
            "block_number": trade.block_number,
            "transaction_hash": trade.transaction_hash,
            "maker": trade.maker,
            "taker": trade.taker,
            "fee": trade.fee,
            "on_chain": True,
        },
    )


def normalize_blockchain_trades(
    trades: list[poly_models.BlockchainTrade],
) -> list[NormalizedTrade]:
    return [normalize_blockchain_trade(t) for t in trades]


# --- FPMM legacy trades ---

def normalize_fpmm_trade(trade: poly_models.FPMMTrade) -> NormalizedTrade:
    """Convert a legacy FPMM trade to NormalizedTrade.

    Timestamp: block timestamp (unix seconds) -> milliseconds. May be None.
    Price: amount/outcome_tokens ratio.
    Size: outcome_tokens in token units (18 decimals).
    """
    ts_ms = trade.timestamp * 1000 if trade.timestamp is not None else 0

    return NormalizedTrade(
        event_ts_ms=ts_ms,
        side="buy" if trade.is_buy else "sell",
        price=trade.price,
        size=trade.size,
        market_id=trade.fpmm_address,
        venue="polymarket",
        raw={
            "block_number": trade.block_number,
            "transaction_hash": trade.transaction_hash,
            "fpmm_address": trade.fpmm_address,
            "trader": trade.trader,
            "fee_amount": trade.fee_amount,
            "outcome_index": trade.outcome_index,
            "on_chain": True,
            "legacy_fpmm": True,
        },
    )


def normalize_fpmm_trades(
    trades: list[poly_models.FPMMTrade],
) -> list[NormalizedTrade]:
    return [normalize_fpmm_trade(t) for t in trades]
