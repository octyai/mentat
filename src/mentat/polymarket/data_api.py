# Polymarket Data API client: leaderboard, positions, trades, activity, holders.
#
# All endpoints are public (no auth). Rate limited via token bucket.
# Base URL: https://data-api.polymarket.com

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DATA_API_URL = "https://data-api.polymarket.com"
DEFAULT_CLOB_API_URL = "https://clob.polymarket.com"
DEFAULT_GAMMA_API_URL = "https://gamma-api.polymarket.com"


@dataclass
class LeaderboardEntry:
    """Single entry from the leaderboard endpoint."""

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
    """Single position from the positions endpoint."""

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
        )


@dataclass
class TradeEntry:
    """Single trade from the trades or activity endpoint."""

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
    """Single closed position."""

    condition_id: str
    title: str
    outcome: str
    realized_pnl: float
    avg_price: float
    total_bought: float
    timestamp: int  # epoch seconds

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> ClosedPositionEntry:
        return cls(
            condition_id=str(raw.get("conditionId", raw.get("condition_id", ""))),
            title=str(raw.get("title", "")),
            outcome=str(raw.get("outcome", "")),
            realized_pnl=_as_float(raw.get("realized_pnl", raw.get("realizedPnl", 0))),
            avg_price=_as_float(raw.get("avg_price", raw.get("avgPrice", 0))),
            total_bought=_as_float(raw.get("total_bought", raw.get("totalBought", 0))),
            timestamp=_as_int(raw.get("timestamp", raw.get("closedAt", 0))),
        )


@dataclass
class HolderEntry:
    """Single holder from the holders endpoint."""

    wallet: str
    amount: float
    pseudonym: str = ""

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> HolderEntry:
        return cls(
            wallet=str(raw.get("proxyWallet", raw.get("wallet", raw.get("address", "")))).lower(),
            amount=_as_float(raw.get("amount", raw.get("size", 0))),
            pseudonym=str(raw.get("pseudonym", raw.get("userName", ""))),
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
    active_position_count: int = 0
    total_value_usd: float = 0.0


class PolymarketDataApi:
    """HTTP client for Polymarket Data API, CLOB API, and Gamma API.

    No auth required for read endpoints. Rate limited via time.sleep().
    """

    def __init__(
        self,
        data_api_url: str = DEFAULT_DATA_API_URL,
        clob_api_url: str = DEFAULT_CLOB_API_URL,
        gamma_api_url: str = DEFAULT_GAMMA_API_URL,
        rate_limit_rps: float = 10.0,
        timeout: float = 30.0,
    ):
        self._data_url = data_api_url.rstrip("/")
        self._clob_url = clob_api_url.rstrip("/")
        self._gamma_url = gamma_api_url.rstrip("/")
        self._min_interval = 1.0 / max(rate_limit_rps, 0.1)
        self._timeout = timeout
        self._last_request_time: float = 0.0

    def _rate_limit(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_request_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request_time = time.monotonic()

    def _get(self, base_url: str, path: str, params: dict[str, Any] | None = None) -> Any:
        self._rate_limit()
        url = f"{base_url}{path}"
        logger.debug("GET %s params=%s", url, params)
        try:
            import httpx
        except ImportError:
            raise NotImplementedError(
                "httpx is required for Data API access. Install with: pip install httpx"
            )
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()

    # ── Leaderboard ────────────────────────────────────────────────────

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
            "limit": limit,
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

    # ── Positions ──────────────────────────────────────────────────────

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
            "limit": limit,
            "offset": offset,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
        })
        if isinstance(raw, list):
            return [PositionEntry.from_api(r) for r in raw]
        return []

    # ── Trades ─────────────────────────────────────────────────────────

    def fetch_trades(
        self,
        wallet: str,
        *,
        limit: int = 500,
        offset: int = 0,
    ) -> list[TradeEntry]:
        """Fetch trade history for a wallet."""
        raw = self._get(self._data_url, "/trades", params={
            "user": wallet,
            "limit": limit,
            "offset": offset,
        })
        if isinstance(raw, list):
            return [TradeEntry.from_api(r) for r in raw]
        return []

    def fetch_trades_all(
        self,
        wallet: str,
        *,
        limit: int = 500,
        max_offset: int = 10000,
    ) -> list[TradeEntry]:
        """Paginate through all trades for a wallet."""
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

    # ── Activity ───────────────────────────────────────────────────────

    def fetch_activity(
        self,
        wallet: str,
        *,
        activity_type: str = "TRADE",
        limit: int = 500,
        offset: int = 0,
        start: int | None = None,
        end: int | None = None,
    ) -> list[TradeEntry]:
        """Fetch on-chain activity for a wallet."""
        params: dict[str, Any] = {
            "user": wallet,
            "type": activity_type,
            "limit": limit,
            "offset": offset,
            "sortBy": "TIMESTAMP",
            "sortDirection": "DESC",
        }
        if start is not None:
            params["start"] = start
        if end is not None:
            params["end"] = end
        raw = self._get(self._data_url, "/activity", params=params)
        if isinstance(raw, list):
            return [TradeEntry.from_api(r) for r in raw]
        return []

    # ── Closed Positions ───────────────────────────────────────────────

    def fetch_closed_positions(
        self,
        wallet: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ClosedPositionEntry]:
        """Fetch closed positions for a wallet."""
        raw = self._get(self._data_url, "/closed-positions", params={
            "user": wallet,
            "limit": limit,
            "offset": offset,
        })
        if isinstance(raw, list):
            return [ClosedPositionEntry.from_api(r) for r in raw]
        return []

    def fetch_closed_positions_all(
        self,
        wallet: str,
        *,
        limit: int = 50,
        max_offset: int = 10000,
    ) -> list[ClosedPositionEntry]:
        """Paginate through all closed positions for a wallet."""
        all_positions: list[ClosedPositionEntry] = []
        offset = 0
        while offset <= max_offset:
            page = self.fetch_closed_positions(wallet, limit=limit, offset=offset)
            if not page:
                break
            all_positions.extend(page)
            if len(page) < limit:
                break
            offset += limit
        return all_positions

    # ── Value ──────────────────────────────────────────────────────────

    def fetch_value(self, wallet: str) -> float:
        """Fetch total USD value of a wallet's positions."""
        raw = self._get(self._data_url, "/value", params={"user": wallet})
        if isinstance(raw, list) and raw:
            return _as_float(raw[0].get("value", raw[0].get("totalValue", 0)))
        if isinstance(raw, dict):
            return _as_float(raw.get("value", raw.get("totalValue", 0)))
        return 0.0

    # ── Holders ────────────────────────────────────────────────────────

    def fetch_holders(
        self,
        condition_id: str,
        *,
        limit: int = 100,
    ) -> list[HolderEntry]:
        """Fetch top holders for a market."""
        raw = self._get(self._data_url, "/holders", params={
            "market": condition_id,
            "limit": limit,
        })
        if isinstance(raw, list):
            return [HolderEntry.from_api(r) for r in raw]
        return []

    # ── CLOB Book Depth ────────────────────────────────────────────────

    def fetch_book_depth(self, token_id: str) -> tuple[float, float]:
        """Fetch total bid/ask depth from CLOB order book.

        Returns (total_bid_usd, total_ask_usd).
        """
        raw = self._get(self._clob_url, "/book", params={"token_id": token_id})
        bids = raw.get("bids", []) if isinstance(raw, dict) else []
        asks = raw.get("asks", []) if isinstance(raw, dict) else []
        total_bid = sum(_as_float(b.get("price", 0)) * _as_float(b.get("size", 0)) for b in bids)
        total_ask = sum(_as_float(a.get("price", 0)) * _as_float(a.get("size", 0)) for a in asks)
        return total_bid, total_ask

    # ── Gamma Markets ──────────────────────────────────────────────────

    def fetch_active_crypto_markets(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Fetch active crypto markets from Gamma API."""
        raw = self._get(self._gamma_url, "/events", params={
            "active": "true",
            "closed": "false",
            "tag": "crypto",
            "limit": limit,
        })
        if isinstance(raw, list):
            return raw
        return []

    # ── Full Profile ───────────────────────────────────────────────────

    def fetch_wallet_profile(self, wallet: str, handle: str = "") -> WalletProfile:
        """Fetch complete profile: positions, trades, closed positions, value."""
        wallet = wallet.lower()
        positions = self.fetch_positions(wallet)
        trades = self.fetch_trades_all(wallet, max_offset=3000)
        closed = self.fetch_closed_positions_all(wallet)
        value = self.fetch_value(wallet)
        active_count = sum(1 for p in positions if p.size > 0)

        return WalletProfile(
            wallet=wallet,
            handle=handle,
            positions=positions,
            trades=trades,
            closed_positions=closed,
            active_position_count=active_count,
            total_value_usd=value,
        )


# ── Helpers ────────────────────────────────────────────────────────────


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
