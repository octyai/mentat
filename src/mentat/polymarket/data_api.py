# Polymarket Data API, CLOB API, and Gamma API client.
#
# All endpoints are public (no auth). Rate limited via token bucket.
#
# Authoritative reference (OpenAPI):
#   Data API: https://docs.polymarket.com/api-reference (data-api-openapi.yaml)
#   CLOB API: https://docs.polymarket.com/api-reference (clob-openapi.yaml)
#   Gamma API: https://docs.polymarket.com/api-reference (gamma-openapi.yaml)

from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DATA_API_URL = "https://data-api.polymarket.com"
DEFAULT_CLOB_API_URL = "https://clob.polymarket.com"
DEFAULT_GAMMA_API_URL = "https://gamma-api.polymarket.com"


# ---------------------------------------------------------------------------
# Data models — match the OpenAPI schemas exactly
# ---------------------------------------------------------------------------


@dataclass
class LeaderboardEntry:
    """TraderLeaderboardEntry from /v1/leaderboard."""

    rank: str
    proxy_wallet: str
    user_name: str
    pnl: float
    vol: float
    profile_image: str = ""
    x_username: str = ""
    verified_badge: bool = False

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> LeaderboardEntry:
        return cls(
            rank=str(raw.get("rank", "")),
            proxy_wallet=str(raw.get("proxyWallet", "")).lower(),
            user_name=str(raw.get("userName", "")),
            pnl=_as_float(raw.get("pnl", 0)),
            vol=_as_float(raw.get("vol", 0)),
            profile_image=str(raw.get("profileImage", "")),
            x_username=str(raw.get("xUsername", "")),
            verified_badge=bool(raw.get("verifiedBadge", False)),
        )


@dataclass
class PositionEntry:
    """Position from /positions.

    OpenAPI sortBy enum: CURRENT, INITIAL, TOKENS, CASHPNL, PERCENTPNL,
                         TITLE, RESOLVING, PRICE, AVGPRICE
    """

    condition_id: str
    title: str
    slug: str
    outcome: str
    size: float
    avg_price: float
    initial_value: float
    current_value: float
    cash_pnl: float
    percent_pnl: float
    realized_pnl: float
    cur_price: float
    total_bought: float = 0.0
    percent_realized_pnl: float = 0.0
    negative_risk: bool = False
    redeemable: bool = False
    mergeable: bool = False
    outcome_index: int = 0
    end_date: str = ""
    event_slug: str = ""

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> PositionEntry:
        return cls(
            condition_id=str(raw.get("conditionId", raw.get("condition_id", ""))),
            title=str(raw.get("title", "")),
            slug=str(raw.get("slug", "")),
            outcome=str(raw.get("outcome", "")),
            size=_as_float(raw.get("size", 0)),
            avg_price=_as_float(raw.get("avgPrice", raw.get("avg_price", 0))),
            initial_value=_as_float(raw.get("initialValue", raw.get("initial_value", 0))),
            current_value=_as_float(raw.get("currentValue", raw.get("current_value", 0))),
            cash_pnl=_as_float(raw.get("cashPnl", raw.get("cash_pnl", 0))),
            percent_pnl=_as_float(raw.get("percentPnl", raw.get("percent_pnl", 0))),
            realized_pnl=_as_float(raw.get("realizedPnl", raw.get("realized_pnl", 0))),
            cur_price=_as_float(raw.get("curPrice", raw.get("cur_price", 0))),
            total_bought=_as_float(raw.get("totalBought", raw.get("total_bought", 0))),
            percent_realized_pnl=_as_float(raw.get("percentRealizedPnl", 0)),
            negative_risk=bool(raw.get("negativeRisk", False)),
            redeemable=bool(raw.get("redeemable", False)),
            mergeable=bool(raw.get("mergeable", False)),
            outcome_index=_as_int(raw.get("outcomeIndex", 0)),
            end_date=str(raw.get("endDate", "")),
            event_slug=str(raw.get("eventSlug", "")),
        )


@dataclass
class TradeEntry:
    """Trade from /trades.

    Note: /trades has NO sortBy param. Results ordered by timestamp DESC.
    """

    condition_id: str
    side: str
    price: float
    size: float
    timestamp: int  # epoch seconds
    title: str = ""
    outcome: str = ""
    transaction_hash: str = ""

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> TradeEntry:
        return cls(
            condition_id=str(raw.get("conditionId", raw.get("condition_id", raw.get("market", "")))),
            side=str(raw.get("side", "")).upper(),
            price=_as_float(raw.get("price", 0)),
            size=_as_float(raw.get("size", raw.get("usdcSize", 0))),
            timestamp=_as_int(raw.get("timestamp", 0)),
            title=str(raw.get("title", "")),
            outcome=str(raw.get("outcome", "")),
            transaction_hash=str(raw.get("transactionHash", raw.get("transaction_hash", ""))),
        )


@dataclass
class ClosedPositionEntry:
    """ClosedPosition from /closed-positions.

    OpenAPI sortBy enum: REALIZEDPNL, TITLE, PRICE, AVGPRICE, TIMESTAMP
    API limit: max 50 per page, offset max 100000.

    Important: these rows are not always standalone trade outcomes. A single
    condition can emit multiple closed rows when a wallet exits via MERGE,
    REDEEM, or two-sided inventory unwinds. Wallet-level and condition-level
    realized PnL remain valid, but row-level win/loss semantics can be
    misleading for multi-leg books.
    """

    condition_id: str
    title: str
    outcome: str
    realized_pnl: float
    avg_price: float
    total_bought: float
    timestamp: int  # epoch seconds
    cur_price: float = 0.0
    slug: str = ""
    event_slug: str = ""
    outcome_index: int = 0

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> ClosedPositionEntry:
        return cls(
            condition_id=str(raw.get("conditionId", raw.get("condition_id", ""))),
            title=str(raw.get("title", "")),
            outcome=str(raw.get("outcome", "")),
            realized_pnl=_as_float(raw.get("realizedPnl", raw.get("realized_pnl", 0))),
            avg_price=_as_float(raw.get("avgPrice", raw.get("avg_price", 0))),
            total_bought=_as_float(raw.get("totalBought", raw.get("total_bought", 0))),
            timestamp=_as_int(raw.get("timestamp", raw.get("closedAt", 0))),
            cur_price=_as_float(raw.get("curPrice", 0)),
            slug=str(raw.get("slug", "")),
            event_slug=str(raw.get("eventSlug", "")),
            outcome_index=_as_int(raw.get("outcomeIndex", 0)),
        )


@dataclass
class ClosedConditionEntry:
    """Condition-collapsed closed PnL view derived from /closed-positions."""

    condition_id: str
    title: str
    event_slug: str
    closed_at: int
    net_realized_pnl: float
    total_bought_sum: float
    row_count: int
    positive_row_count: int
    negative_row_count: int
    both_positive: bool = False
    mixed_sign: bool = False
    legs: list[ClosedPositionEntry] = field(default_factory=list)


@dataclass
class HolderEntry:
    """Holder from /holders (nested inside MetaHolder.holders[])."""

    wallet: str
    amount: float
    pseudonym: str = ""
    outcome_index: int = 0

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> HolderEntry:
        return cls(
            wallet=str(raw.get("proxyWallet", raw.get("wallet", raw.get("address", "")))).lower(),
            amount=_as_float(raw.get("amount", raw.get("size", 0))),
            pseudonym=str(raw.get("pseudonym", raw.get("userName", raw.get("name", "")))),
            outcome_index=_as_int(raw.get("outcomeIndex", 0)),
        )


@dataclass
class MarketPositionEntry:
    """MarketPositionV1 from /v1/market-positions.

    OpenAPI sortBy enum: TOKENS, CASH_PNL, REALIZED_PNL, TOTAL_PNL
    """

    proxy_wallet: str
    condition_id: str
    outcome: str
    size: float
    avg_price: float
    curr_price: float
    current_value: float
    cash_pnl: float
    realized_pnl: float
    total_pnl: float
    total_bought: float = 0.0
    outcome_index: int = 0
    name: str = ""

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> MarketPositionEntry:
        return cls(
            proxy_wallet=str(raw.get("proxyWallet", "")).lower(),
            condition_id=str(raw.get("conditionId", "")),
            outcome=str(raw.get("outcome", "")),
            size=_as_float(raw.get("size", 0)),
            avg_price=_as_float(raw.get("avgPrice", 0)),
            curr_price=_as_float(raw.get("currPrice", 0)),
            current_value=_as_float(raw.get("currentValue", 0)),
            cash_pnl=_as_float(raw.get("cashPnl", 0)),
            realized_pnl=_as_float(raw.get("realizedPnl", 0)),
            total_pnl=_as_float(raw.get("totalPnl", 0)),
            total_bought=_as_float(raw.get("totalBought", 0)),
            outcome_index=_as_int(raw.get("outcomeIndex", 0)),
            name=str(raw.get("name", "")),
        )


@dataclass
class WalletProfile:
    """Aggregated profile for a single wallet."""

    wallet: str
    handle: str = ""
    pnl_usd: float = 0.0
    volume: float = 0.0
    positions: list[PositionEntry] = field(default_factory=list)
    trades: list[TradeEntry] = field(default_factory=list)
    closed_positions: list[ClosedPositionEntry] = field(default_factory=list)
    closed_conditions: list[ClosedConditionEntry] = field(default_factory=list)
    active_position_count: int = 0
    total_value_usd: float = 0.0


class PolymarketDataApi:
    """HTTP client for Polymarket Data API, CLOB API, and Gamma API.

    All read endpoints are public (no auth). Rate limited via token bucket.
    Uses a persistent httpx.Client for connection pooling and keepalive.

    Endpoint coverage (Data API):
        /v1/leaderboard         — fetch_leaderboard, fetch_leaderboard_all
        /positions              — fetch_positions
        /trades                 — fetch_trades, fetch_trades_all
        /activity               — fetch_activity
        /closed-positions       — fetch_closed_positions, fetch_closed_positions_all
        /value                  — fetch_value
        /holders                — fetch_holders
        /traded                 — fetch_traded
        /oi                     — fetch_open_interest
        /live-volume            — fetch_live_volume
        /v1/market-positions    — fetch_market_positions

    Endpoint coverage (CLOB API):
        /book                   — fetch_book, fetch_book_depth
        /price                  — fetch_price
        /midpoint               — fetch_midpoint
        /spread                 — fetch_spread
        /tick-size              — fetch_tick_size

    Endpoint coverage (Gamma API):
        /events                 — fetch_events, fetch_active_crypto_markets
        /markets                — fetch_gamma_markets
    """

    def __init__(
        self,
        data_api_url: str = DEFAULT_DATA_API_URL,
        clob_api_url: str = DEFAULT_CLOB_API_URL,
        gamma_api_url: str = DEFAULT_GAMMA_API_URL,
        rate_limit_rps: float = 10.0,
        timeout: float = 30.0,
    ):
        import threading
        import httpx

        self._data_url = data_api_url.rstrip("/")
        self._clob_url = clob_api_url.rstrip("/")
        self._gamma_url = gamma_api_url.rstrip("/")
        self._min_interval = 1.0 / max(rate_limit_rps, 0.1)
        self._timeout = timeout
        self._last_request_time: float = 0.0
        self._rate_lock = threading.Lock()
        self._client = httpx.Client(
            timeout=timeout,
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
            ),
            http2=True,
        )

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> PolymarketDataApi:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _rate_limit(self) -> None:
        with self._rate_lock:
            now = time.monotonic()
            elapsed = now - self._last_request_time
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last_request_time = time.monotonic()

    def _get(self, base_url: str, path: str, params: dict[str, Any] | None = None) -> Any:
        self._rate_limit()
        url = f"{base_url}{path}"
        logger.debug("GET %s params=%s", url, params)
        resp = self._client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()

    # ── Leaderboard (/v1/leaderboard) ─────────────────────────────────
    # category: OVERALL|POLITICS|SPORTS|CRYPTO|CULTURE|MENTIONS|WEATHER|ECONOMICS|TECH|FINANCE
    # timePeriod: DAY|WEEK|MONTH|ALL
    # orderBy: PNL|VOL
    # limit: 1-50, offset: 0-1000

    def fetch_leaderboard(
        self,
        *,
        category: str = "CRYPTO",
        time_period: str = "ALL",
        order_by: str = "PNL",
        limit: int = 50,
        offset: int = 0,
    ) -> list[LeaderboardEntry]:
        """Fetch one page of leaderboard results."""
        raw = self._get(self._data_url, "/v1/leaderboard", params={
            "category": category,
            "timePeriod": time_period,
            "orderBy": order_by,
            "limit": min(limit, 50),
            "offset": offset,
        })
        if isinstance(raw, list):
            return [LeaderboardEntry.from_api(r) for r in raw]
        return []

    def fetch_leaderboard_all(
        self,
        *,
        category: str = "CRYPTO",
        time_period: str = "ALL",
        order_by: str = "PNL",
        limit: int = 50,
        max_offset: int = 1000,
    ) -> list[LeaderboardEntry]:
        """Paginate through leaderboard until exhausted or max_offset reached."""
        all_entries: list[LeaderboardEntry] = []
        offset = 0
        while offset <= max_offset:
            page = self.fetch_leaderboard(
                category=category,
                time_period=time_period,
                order_by=order_by,
                limit=limit,
                offset=offset,
            )
            if not page:
                break
            all_entries.extend(page)
            if len(page) < limit:
                break
            offset += limit
        logger.info(
            "leaderboard fetched: category=%s period=%s total=%d",
            category, time_period, len(all_entries),
        )
        return all_entries

    # ── Positions (/positions) ────────────────────────────────────────
    # sortBy: CURRENT|INITIAL|TOKENS|CASHPNL|PERCENTPNL|TITLE|RESOLVING|PRICE|AVGPRICE
    # limit: 0-500, offset: 0-10000

    def fetch_positions(
        self,
        wallet: str,
        *,
        limit: int = 500,
        offset: int = 0,
        sort_by: str = "CASHPNL",
        sort_direction: str = "DESC",
    ) -> list[PositionEntry]:
        """Fetch current positions for a wallet."""
        raw = self._get(self._data_url, "/positions", params={
            "user": wallet,
            "limit": min(limit, 500),
            "offset": offset,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
        })
        if isinstance(raw, list):
            return [PositionEntry.from_api(r) for r in raw]
        return []

    # ── Trades (/trades) ──────────────────────────────────────────────
    # No sortBy param. limit: 0-10000, offset: 0-10000

    def fetch_trades(
        self,
        wallet: str | None = None,
        *,
        limit: int = 500,
        offset: int = 0,
    ) -> list[TradeEntry]:
        """Fetch trade history. If wallet is None, returns global trades."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if wallet is not None:
            params["user"] = wallet
        raw = self._get(self._data_url, "/trades", params=params)
        if isinstance(raw, list):
            return [TradeEntry.from_api(r) for r in raw]
        return []

    def fetch_trades_all(
        self,
        wallet: str | None = None,
        *,
        limit: int = 500,
        max_offset: int = 10000,
    ) -> list[TradeEntry]:
        """Paginate through all trades. If wallet is None, returns global trades."""
        all_trades: list[TradeEntry] = []
        offset = 0
        while offset <= max_offset:
            page = self.fetch_trades(wallet, limit=limit, offset=offset)
            if not page:
                break
            all_trades.extend(page)
            if len(page) < limit:
                break
            offset += limit
        return all_trades

    # ── Activity (/activity) ──────────────────────────────────────────
    # type: TRADE|SPLIT|MERGE|REDEEM|REWARD|CONVERSION|MAKER_REBATE
    # sortBy: TIMESTAMP|TOKENS|CASH
    # limit: 0-500, offset: 0-10000

    def fetch_activity(
        self,
        wallet: str,
        *,
        activity_type: str = "TRADE",
        limit: int = 500,
        offset: int = 0,
        sort_by: str = "TIMESTAMP",
        sort_direction: str = "DESC",
        start: int | None = None,
        end: int | None = None,
    ) -> list[TradeEntry]:
        """Fetch on-chain activity for a wallet."""
        params: dict[str, Any] = {
            "user": wallet,
            "type": activity_type,
            "limit": min(limit, 500),
            "offset": offset,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
        }
        if start is not None:
            params["start"] = start
        if end is not None:
            params["end"] = end
        raw = self._get(self._data_url, "/activity", params=params)
        if isinstance(raw, list):
            return [TradeEntry.from_api(r) for r in raw]
        return []

    # ── Closed Positions (/closed-positions) ──────────────────────────
    # sortBy: REALIZEDPNL|TITLE|PRICE|AVGPRICE|TIMESTAMP
    # limit: 0-50, offset: 0-100000

    def fetch_closed_positions(
        self,
        wallet: str,
        *,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "TIMESTAMP",
        sort_direction: str = "DESC",
    ) -> list[ClosedPositionEntry]:
        """Fetch closed positions for a wallet.

        Default sort is by timestamp (chronological), NOT by realizedPnl.
        The Polymarket API defaults to PnL-sorted results, which puts all winners
        first and all losers last — causing truncated pagination to show 100% WR.
        """
        raw = self._get(self._data_url, "/closed-positions", params={
            "user": wallet,
            "limit": min(limit, 50),
            "offset": offset,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
        })
        if isinstance(raw, list):
            return [ClosedPositionEntry.from_api(r) for r in raw]
        return []

    def fetch_closed_positions_all(
        self,
        wallet: str,
        *,
        limit: int = 50,
        max_offset: int = 100000,
    ) -> list[ClosedPositionEntry]:
        """Paginate through all closed positions for a wallet.

        Uses chronological sort (TIMESTAMP DESC) so wins and losses are
        interleaved on every page. Even if pagination is truncated, the
        win/loss ratio is representative of the wallet's actual performance.
        """
        all_positions: list[ClosedPositionEntry] = []
        offset = 0
        while offset <= max_offset:
            page = self.fetch_closed_positions(
                wallet, limit=limit, offset=offset,
                sort_by="TIMESTAMP", sort_direction="DESC",
            )
            if not page:
                break
            all_positions.extend(page)
            if len(page) < limit:
                break
            offset += limit
        return all_positions

    # ── Value (/value) ────────────────────────────────────────────────

    def fetch_value(self, wallet: str, *, market: str | None = None) -> float:
        """Fetch total USD value of a wallet's positions."""
        params: dict[str, Any] = {"user": wallet}
        if market is not None:
            params["market"] = market
        raw = self._get(self._data_url, "/value", params=params)
        if isinstance(raw, list) and raw:
            return _as_float(raw[0].get("value", raw[0].get("totalValue", 0)))
        if isinstance(raw, dict):
            return _as_float(raw.get("value", raw.get("totalValue", 0)))
        return 0.0

    # ── Holders (/holders) ────────────────────────────────────────────
    # Response is MetaHolder[] = [{token, holders: [Holder]}]
    # limit: 0-20 (per token)

    def fetch_holders(
        self,
        condition_id: str,
        *,
        limit: int = 20,
    ) -> list[HolderEntry]:
        """Fetch top holders for a market. Flattens MetaHolder groups."""
        raw = self._get(self._data_url, "/holders", params={
            "market": condition_id,
            "limit": min(limit, 20),
        })
        holders: list[HolderEntry] = []
        if isinstance(raw, list):
            for item in raw:
                # MetaHolder format: {token: str, holders: [...]}
                if isinstance(item, dict) and "holders" in item:
                    for h in item["holders"]:
                        holders.append(HolderEntry.from_api(h))
                else:
                    # Flat holder format (legacy)
                    holders.append(HolderEntry.from_api(item))
        return holders

    # ── Traded (/traded) ──────────────────────────────────────────────

    def fetch_traded(self, wallet: str) -> int:
        """Fetch total number of markets a user has traded."""
        raw = self._get(self._data_url, "/traded", params={"user": wallet})
        if isinstance(raw, dict):
            return _as_int(raw.get("traded", 0))
        return 0

    # ── Open Interest (/oi) ───────────────────────────────────────────

    def fetch_open_interest(self, condition_id: str) -> float:
        """Fetch open interest for a market."""
        raw = self._get(self._data_url, "/oi", params={"market": condition_id})
        if isinstance(raw, list) and raw:
            return _as_float(raw[0].get("value", 0))
        if isinstance(raw, dict):
            return _as_float(raw.get("value", 0))
        return 0.0

    # ── Live Volume (/live-volume) ────────────────────────────────────

    def fetch_live_volume(self, event_id: int) -> dict[str, Any]:
        """Fetch live volume for an event.

        Returns {total: float, markets: [{market: str, value: float}]}.
        """
        raw = self._get(self._data_url, "/live-volume", params={"id": event_id})
        if isinstance(raw, dict):
            return raw
        return {"total": 0.0, "markets": []}

    # ── Market Positions (/v1/market-positions) ───────────────────────
    # status: OPEN|CLOSED|ALL
    # sortBy: TOKENS|CASH_PNL|REALIZED_PNL|TOTAL_PNL
    # limit: 0-500, offset: 0-10000

    def fetch_market_positions(
        self,
        condition_id: str,
        *,
        user: str | None = None,
        status: str = "ALL",
        sort_by: str = "TOTAL_PNL",
        sort_direction: str = "DESC",
        limit: int = 50,
        offset: int = 0,
    ) -> list[MarketPositionEntry]:
        """Fetch positions for a market, grouped by outcome token.

        Returns flattened list from the MetaMarketPositionV1 response.
        """
        params: dict[str, Any] = {
            "market": condition_id,
            "status": status,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
            "limit": min(limit, 500),
            "offset": offset,
        }
        if user is not None:
            params["user"] = user
        raw = self._get(self._data_url, "/v1/market-positions", params=params)
        positions: list[MarketPositionEntry] = []
        if isinstance(raw, list):
            for meta in raw:
                if isinstance(meta, dict) and "positions" in meta:
                    for p in meta["positions"]:
                        positions.append(MarketPositionEntry.from_api(p))
                elif isinstance(meta, dict):
                    positions.append(MarketPositionEntry.from_api(meta))
        return positions

    # ── CLOB: Order Book (/book) ──────────────────────────────────────

    def fetch_book(self, token_id: str) -> dict[str, Any]:
        """Fetch raw order book for a token. Returns {bids: [...], asks: [...]}."""
        raw = self._get(self._clob_url, "/book", params={"token_id": token_id})
        if isinstance(raw, dict):
            return raw
        return {"bids": [], "asks": []}

    def fetch_book_depth(self, token_id: str) -> tuple[float, float]:
        """Fetch total bid/ask depth from CLOB order book.

        Returns (total_bid_usd, total_ask_usd).
        """
        raw = self.fetch_book(token_id)
        bids = raw.get("bids", [])
        asks = raw.get("asks", [])
        total_bid = sum(_as_float(b.get("price", 0)) * _as_float(b.get("size", 0)) for b in bids)
        total_ask = sum(_as_float(a.get("price", 0)) * _as_float(a.get("size", 0)) for a in asks)
        return total_bid, total_ask

    # ── CLOB: Pricing (/price, /midpoint, /spread) ───────────────────

    def fetch_price(self, token_id: str, side: str = "BUY") -> float:
        """Fetch best market price for a token and side (BUY or SELL)."""
        raw = self._get(self._clob_url, "/price", params={
            "token_id": token_id,
            "side": side.upper(),
        })
        if isinstance(raw, dict):
            return _as_float(raw.get("price", 0))
        return 0.0

    def fetch_midpoint(self, token_id: str) -> float:
        """Fetch midpoint price (average of best bid and best ask)."""
        raw = self._get(self._clob_url, "/midpoint", params={"token_id": token_id})
        if isinstance(raw, dict):
            return _as_float(raw.get("mid", 0))
        return 0.0

    def fetch_spread(self, token_id: str) -> dict[str, float]:
        """Fetch bid-ask spread for a token.

        Returns {bid: float, ask: float, spread: float}.
        """
        raw = self._get(self._clob_url, "/spread", params={"token_id": token_id})
        if isinstance(raw, dict):
            return {
                "bid": _as_float(raw.get("bid", 0)),
                "ask": _as_float(raw.get("ask", 0)),
                "spread": _as_float(raw.get("spread", 0)),
            }
        return {"bid": 0.0, "ask": 0.0, "spread": 0.0}

    def fetch_tick_size(self, token_id: str) -> float:
        """Fetch minimum tick size (price increment) for a token."""
        raw = self._get(self._clob_url, "/tick-size", params={"token_id": token_id})
        if isinstance(raw, dict):
            return _as_float(raw.get("minimum_tick_size", 0))
        return 0.0

    # ── Gamma: Events (/events) ───────────────────────────────────────

    def fetch_events(
        self,
        *,
        active: bool | None = None,
        closed: bool | None = None,
        tag: str | None = None,
        limit: int = 100,
        offset: int = 0,
        order: str | None = None,
        ascending: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch events from Gamma API."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if active is not None:
            params["active"] = str(active).lower()
        if closed is not None:
            params["closed"] = str(closed).lower()
        if tag is not None:
            params["tag"] = tag
        if order is not None:
            params["order"] = order
        if ascending:
            params["ascending"] = "true"
        raw = self._get(self._gamma_url, "/events", params=params)
        if isinstance(raw, list):
            return raw
        return []

    def fetch_active_crypto_markets(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Fetch active crypto markets from Gamma API.

        The Gamma /events endpoint returns events with nested markets[].
        We flatten to individual markets so each has a conditionId.
        """
        events = self.fetch_events(active=True, closed=False, tag="crypto", limit=limit)
        markets: list[dict[str, Any]] = []
        for event in events:
            nested = event.get("markets", [])
            if isinstance(nested, list):
                markets.extend(nested)
        return markets

    # ── Gamma: Markets (/markets) ─────────────────────────────────────

    def fetch_gamma_markets(
        self,
        *,
        active: bool | None = None,
        closed: bool | None = None,
        condition_ids: str | None = None,
        limit: int = 100,
        offset: int = 0,
        order: str | None = None,
        ascending: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch markets directly from Gamma API (flat listing)."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if active is not None:
            params["active"] = str(active).lower()
        if closed is not None:
            params["closed"] = str(closed).lower()
        if condition_ids is not None:
            params["condition_ids"] = condition_ids
        if order is not None:
            params["order"] = order
        if ascending:
            params["ascending"] = "true"
        raw = self._get(self._gamma_url, "/markets", params=params)
        if isinstance(raw, list):
            return raw
        return []

    # ── Full Profile ──────────────────────────────────────────────────

    def fetch_wallet_profile(self, wallet: str, handle: str = "") -> WalletProfile:
        """Fetch complete profile: positions, trades, closed positions, value.

        The four data fetches run concurrently via threads for ~3-4x speedup
        per wallet (each waits on HTTP I/O, not CPU).
        """
        from concurrent.futures import ThreadPoolExecutor

        wallet = wallet.lower()

        with ThreadPoolExecutor(max_workers=4) as pool:
            f_positions = pool.submit(self.fetch_positions, wallet)
            f_trades = pool.submit(self.fetch_trades_all, wallet, max_offset=2000)
            f_closed = pool.submit(self.fetch_closed_positions_all, wallet)
            f_value = pool.submit(self.fetch_value, wallet)

            positions = f_positions.result()
            trades = f_trades.result()
            closed = f_closed.result()
            value = f_value.result()

        active_count = sum(1 for p in positions if p.size > 0)
        closed_conditions = collapse_closed_positions_by_condition(closed)

        return WalletProfile(
            wallet=wallet,
            handle=handle,
            positions=positions,
            trades=trades,
            closed_positions=closed,
            closed_conditions=closed_conditions,
            active_position_count=active_count,
            total_value_usd=value,
        )


# ── Helpers ────────────────────────────────────────────────────────────


def collapse_closed_positions_by_condition(
    rows: list[ClosedPositionEntry],
) -> list[ClosedConditionEntry]:
    """Collapse raw closed-position rows into condition-net realized PnL units.

    Polymarket can distribute realized PnL for a single condition across
    multiple rows when the wallet exits via MERGE, REDEEM, or other multi-leg
    inventory paths. This helper preserves wallet-level PnL while producing a
    more faithful unit for scoring and win/loss analytics.
    """
    grouped: dict[str, list[ClosedPositionEntry]] = defaultdict(list)
    for row in rows:
        grouped[row.condition_id].append(row)

    collapsed: list[ClosedConditionEntry] = []
    for condition_id, legs in grouped.items():
        ordered = sorted(legs, key=lambda leg: leg.timestamp, reverse=True)
        positive_row_count = sum(1 for leg in ordered if leg.realized_pnl > 0)
        negative_row_count = sum(1 for leg in ordered if leg.realized_pnl < 0)
        latest = ordered[0]
        collapsed.append(ClosedConditionEntry(
            condition_id=condition_id,
            title=latest.title,
            event_slug=latest.event_slug,
            closed_at=max(leg.timestamp for leg in ordered),
            net_realized_pnl=sum(leg.realized_pnl for leg in ordered),
            total_bought_sum=sum(leg.total_bought for leg in ordered),
            row_count=len(ordered),
            positive_row_count=positive_row_count,
            negative_row_count=negative_row_count,
            both_positive=positive_row_count >= 2,
            mixed_sign=positive_row_count > 0 and negative_row_count > 0,
            legs=ordered,
        ))

    return sorted(collapsed, key=lambda entry: entry.closed_at, reverse=True)


def _as_float(v: Any) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return 0.0
    return 0.0


def _as_int(v: Any) -> int:
    if v is None:
        return 0
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            return int(s)
        except ValueError:
            try:
                return int(float(s))
            except ValueError:
                return 0
    return 0
