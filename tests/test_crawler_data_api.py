# Tests for mentat.polymarket.data_api — dataclass parsing + helpers.
#
# These tests validate the from_api() classmethods and type coercion,
# not actual HTTP calls.

import pytest

from mentat.polymarket.data_api import (
    ClosedConditionEntry,
    ClosedPositionEntry,
    HolderEntry,
    LeaderboardEntry,
    PositionEntry,
    TradeEntry,
    WalletProfile,
    collapse_closed_positions_by_condition,
)


# ── LeaderboardEntry.from_api ─────────────────────────────────────────


def test_leaderboard_entry_basic():
    raw = {
        "rank": "42",
        "proxyWallet": "0xAbC123",
        "userName": "CryptoKing",
        "pnl": 85000.5,
        "vol": 1200000,
        "profileImage": "https://img.example.com/abc.png",
        "xUsername": "cryptoking",
        "verifiedBadge": True,
    }
    e = LeaderboardEntry.from_api(raw)
    assert e.rank == "42"
    assert e.proxy_wallet == "0xabc123"  # lowercased
    assert e.user_name == "CryptoKing"
    assert e.pnl == 85000.5
    assert e.vol == 1200000.0
    assert e.verified_badge is True


def test_leaderboard_entry_string_numbers():
    raw = {"rank": "1", "proxyWallet": "0xABC", "userName": "", "pnl": "42000.5", "vol": "800000"}
    e = LeaderboardEntry.from_api(raw)
    assert e.pnl == 42000.5
    assert e.vol == 800000.0


def test_leaderboard_entry_missing_fields():
    e = LeaderboardEntry.from_api({})
    assert e.proxy_wallet == ""
    assert e.pnl == 0.0
    assert e.verified_badge is False


# ── PositionEntry.from_api ────────────────────────────────────────────


def test_position_entry_camelcase():
    raw = {
        "conditionId": "cond1",
        "title": "BTC above 100k",
        "slug": "btc-100k",
        "outcome": "Yes",
        "size": "150",
        "avgPrice": "0.55",
        "initialValue": "82.5",
        "currentValue": "90.0",
        "cashPnl": "7.5",
        "percentPnl": "9.09",
        "realizedPnl": "0",
        "curPrice": "0.60",
    }
    p = PositionEntry.from_api(raw)
    assert p.condition_id == "cond1"
    assert p.title == "BTC above 100k"
    assert p.size == 150.0
    assert p.avg_price == 0.55
    assert p.cur_price == 0.60


def test_position_entry_snake_case():
    raw = {
        "condition_id": "cond2",
        "title": "ETH merge",
        "slug": "eth-merge",
        "outcome": "No",
        "size": 200,
        "avg_price": 0.40,
        "initial_value": 80,
        "current_value": 60,
        "cash_pnl": -20,
        "percent_pnl": -25,
        "realized_pnl": 0,
        "cur_price": 0.30,
    }
    p = PositionEntry.from_api(raw)
    assert p.condition_id == "cond2"
    assert p.cash_pnl == -20.0


# ── TradeEntry.from_api ───────────────────────────────────────────────


def test_trade_entry_basic():
    raw = {
        "conditionId": "cond1",
        "side": "buy",
        "price": 0.55,
        "size": 100,
        "timestamp": 1700000000,
        "title": "BTC above 100k",
        "outcome": "Yes",
        "transactionHash": "0xhash123",
    }
    t = TradeEntry.from_api(raw)
    assert t.condition_id == "cond1"
    assert t.side == "BUY"
    assert t.price == 0.55
    assert t.timestamp == 1700000000
    assert t.transaction_hash == "0xhash123"


def test_trade_entry_alternative_keys():
    raw = {
        "condition_id": "c2",
        "side": "SELL",
        "price": "0.40",
        "usdcSize": "200",
        "timestamp": "1700000000",
        "transaction_hash": "0xhash456",
    }
    t = TradeEntry.from_api(raw)
    assert t.condition_id == "c2"
    assert t.size == 200.0
    assert t.timestamp == 1700000000


def test_trade_entry_market_key():
    raw = {"market": "m1", "side": "buy", "price": 0.5, "size": 10, "timestamp": 1700000000}
    t = TradeEntry.from_api(raw)
    assert t.condition_id == "m1"


# ── ClosedPositionEntry.from_api ──────────────────────────────────────


def test_closed_position_entry_camelcase():
    raw = {
        "conditionId": "cond1",
        "title": "BTC above 100k",
        "outcome": "Yes",
        "realizedPnl": 500.0,
        "avgPrice": 0.55,
        "totalBought": 1000.0,
        "closedAt": 1700100000,
    }
    c = ClosedPositionEntry.from_api(raw)
    assert c.realized_pnl == 500.0
    assert c.timestamp == 1700100000


def test_closed_position_entry_snake_case():
    raw = {
        "condition_id": "cond2",
        "title": "Test",
        "outcome": "No",
        "realized_pnl": -200.0,
        "avg_price": 0.60,
        "total_bought": 500.0,
        "timestamp": 1700200000,
    }
    c = ClosedPositionEntry.from_api(raw)
    assert c.realized_pnl == -200.0
    assert c.timestamp == 1700200000


# ── HolderEntry.from_api ─────────────────────────────────────────────


def test_holder_entry_proxy_wallet():
    raw = {"proxyWallet": "0xABC", "amount": 5000.0, "pseudonym": "whale"}
    h = HolderEntry.from_api(raw)
    assert h.wallet == "0xabc"
    assert h.amount == 5000.0
    assert h.pseudonym == "whale"


def test_holder_entry_alternative_keys():
    raw = {"address": "0xDEF", "size": "3000"}
    h = HolderEntry.from_api(raw)
    assert h.wallet == "0xdef"
    assert h.amount == 3000.0


def test_holder_entry_empty():
    h = HolderEntry.from_api({})
    assert h.wallet == ""
    assert h.amount == 0.0


# ── WalletProfile ─────────────────────────────────────────────────────


def test_wallet_profile_defaults():
    p = WalletProfile(wallet="0xtest")
    assert p.positions == []
    assert p.trades == []
    assert p.closed_positions == []
    assert p.closed_conditions == []
    assert p.active_position_count == 0
    assert p.total_value_usd == 0.0


def test_collapse_closed_positions_by_condition_single_row():
    rows = [ClosedPositionEntry(
        condition_id="cond1", title="BTC above 100k", outcome="Yes",
        realized_pnl=120.0, avg_price=0.40, total_bought=200.0,
        timestamp=1700100000, event_slug="btc-100k", outcome_index=1,
    )]
    collapsed = collapse_closed_positions_by_condition(rows)
    assert len(collapsed) == 1
    c = collapsed[0]
    assert isinstance(c, ClosedConditionEntry)
    assert c.condition_id == "cond1"
    assert c.net_realized_pnl == 120.0
    assert c.row_count == 1
    assert c.both_positive is False
    assert c.mixed_sign is False


def test_collapse_closed_positions_by_condition_merge_redeem_pair():
    rows = [
        ClosedPositionEntry(
            condition_id="cond-merge", title="Spread: Manchester City FC (-1.5)", outcome="Real Madrid CF",
            realized_pnl=1181.842937, avg_price=0.517446, total_bought=82232.707264,
            timestamp=1773840615, cur_price=1.0, event_slug="ucl-spread", outcome_index=0,
        ),
        ClosedPositionEntry(
            condition_id="cond-merge", title="Spread: Manchester City FC (-1.5)", outcome="Manchester City FC",
            realized_pnl=2510.9621, avg_price=0.46739, total_bought=76999.757768,
            timestamp=1773779451, cur_price=0.0, event_slug="ucl-spread", outcome_index=1,
        ),
    ]
    collapsed = collapse_closed_positions_by_condition(rows)
    assert len(collapsed) == 1
    c = collapsed[0]
    assert c.net_realized_pnl == pytest.approx(3692.805037)
    assert c.total_bought_sum == pytest.approx(159232.465032)
    assert c.row_count == 2
    assert c.positive_row_count == 2
    assert c.negative_row_count == 0
    assert c.both_positive is True
    assert c.mixed_sign is False
    assert c.closed_at == 1773840615
    assert [leg.outcome for leg in c.legs] == ["Real Madrid CF", "Manchester City FC"]


def test_collapse_closed_positions_by_condition_mixed_sign():
    rows = [
        ClosedPositionEntry(
            condition_id="cond-mixed", title="Race", outcome="A",
            realized_pnl=150.0, avg_price=0.4, total_bought=250.0, timestamp=20,
        ),
        ClosedPositionEntry(
            condition_id="cond-mixed", title="Race", outcome="B",
            realized_pnl=-50.0, avg_price=0.6, total_bought=80.0, timestamp=10,
        ),
    ]
    collapsed = collapse_closed_positions_by_condition(rows)
    assert len(collapsed) == 1
    c = collapsed[0]
    assert c.net_realized_pnl == 100.0
    assert c.positive_row_count == 1
    assert c.negative_row_count == 1
    assert c.both_positive is False
    assert c.mixed_sign is True


# ── Type coercion edge cases ─────────────────────────────────────────


def test_string_number_coercion():
    raw = {"rank": "1", "proxyWallet": "0x1", "userName": "", "pnl": "not_a_number", "vol": ""}
    e = LeaderboardEntry.from_api(raw)
    assert e.pnl == 0.0
    assert e.vol == 0.0


def test_none_values_coercion():
    raw = {"rank": "1", "proxyWallet": "0x1", "userName": "", "pnl": None, "vol": None}
    e = LeaderboardEntry.from_api(raw)
    assert e.pnl == 0.0
    assert e.vol == 0.0


# ── fetch_active_crypto_markets flattening ────────────────────────────


def test_fetch_active_crypto_markets_flattens_events():
    """Gamma /events returns events with nested markets[]; we flatten."""
    from unittest.mock import patch, MagicMock
    from mentat.polymarket.data_api import PolymarketDataApi

    gamma_response = [
        {
            "id": "1",
            "title": "Bitcoin event",
            "markets": [
                {"id": "m1", "conditionId": "0xaaa"},
                {"id": "m2", "conditionId": "0xbbb"},
            ],
        },
        {
            "id": "2",
            "title": "Ethereum event",
            "markets": [
                {"id": "m3", "conditionId": "0xccc"},
            ],
        },
    ]

    api = PolymarketDataApi.__new__(PolymarketDataApi)
    api._gamma_url = "https://gamma-api.polymarket.com"
    api._min_interval = 0
    api._timeout = 5.0
    api._last_request_time = 0.0

    with patch.object(api, "_get", return_value=gamma_response):
        markets = api.fetch_active_crypto_markets(limit=10)

    assert len(markets) == 3
    assert markets[0]["conditionId"] == "0xaaa"
    assert markets[1]["conditionId"] == "0xbbb"
    assert markets[2]["conditionId"] == "0xccc"


def test_fetch_active_crypto_markets_no_markets_key():
    """Events without a markets key are skipped."""
    from unittest.mock import patch
    from mentat.polymarket.data_api import PolymarketDataApi

    gamma_response = [
        {"id": "1", "title": "No markets"},
        {"id": "2", "title": "Has markets", "markets": [{"conditionId": "0xddd"}]},
    ]

    api = PolymarketDataApi.__new__(PolymarketDataApi)
    api._gamma_url = "https://gamma-api.polymarket.com"
    api._min_interval = 0
    api._timeout = 5.0
    api._last_request_time = 0.0

    with patch.object(api, "_get", return_value=gamma_response):
        markets = api.fetch_active_crypto_markets(limit=10)

    assert len(markets) == 1
    assert markets[0]["conditionId"] == "0xddd"


def test_fetch_active_crypto_markets_empty_response():
    """Non-list response returns empty."""
    from unittest.mock import patch
    from mentat.polymarket.data_api import PolymarketDataApi

    api = PolymarketDataApi.__new__(PolymarketDataApi)
    api._gamma_url = "https://gamma-api.polymarket.com"
    api._min_interval = 0
    api._timeout = 5.0
    api._last_request_time = 0.0

    with patch.object(api, "_get", return_value={}):
        markets = api.fetch_active_crypto_markets(limit=10)

    assert markets == []
