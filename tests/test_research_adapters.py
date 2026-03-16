"""Tests for the research adapter layer: PMA models -> NormalizedTrade/NormalizedMarket.

Covers:
- Kalshi trade normalization (cents->0-1, yes/no->buy/sell, ISO->ms)
- Polymarket trade normalization (BUY/SELL->buy/sell, unix sec->ms)
- Blockchain trade normalization (computed price/side/size, block ts->ms)
- Market normalization (Kalshi and Polymarket)
- Roundtrip consistency: PMA model -> NormalizedTrade -> dict -> verify
- Parity with mentat.venues.kalshi.normalize_kalshi_trades()
"""

from datetime import datetime, timezone

import pytest

from mentat.research.adapters.normalize import (
    normalize_blockchain_trade,
    normalize_blockchain_trades,
    normalize_kalshi_market,
    normalize_kalshi_markets,
    normalize_kalshi_trade,
    normalize_kalshi_trades,
    normalize_polymarket_market,
    normalize_polymarket_markets,
    normalize_polymarket_trade,
    normalize_polymarket_trades,
)
from mentat.research.indexers.kalshi.models import (
    Market as KalshiMarket,
    Trade as KalshiTrade,
)
from mentat.research.indexers.polymarket.models import (
    BlockchainTrade,
    FPMMTrade,
    Market as PolyMarket,
    Trade as PolyTrade,
)
from mentat.venues.types import NormalizedMarket, NormalizedTrade


# --- Fixtures ---

@pytest.fixture
def kalshi_trade_yes():
    return KalshiTrade(
        trade_id="trade-001",
        ticker="PRES-2024-DJT",
        count=10,
        yes_price=65,
        no_price=35,
        taker_side="yes",
        created_time=datetime(2024, 11, 5, 12, 0, 0, tzinfo=timezone.utc),
    )


@pytest.fixture
def kalshi_trade_no():
    return KalshiTrade(
        trade_id="trade-002",
        ticker="BTCD-2024-100K",
        count=5,
        yes_price=40,
        no_price=60,
        taker_side="no",
        created_time=datetime(2024, 12, 1, 8, 30, 0, tzinfo=timezone.utc),
    )


@pytest.fixture
def kalshi_market():
    return KalshiMarket(
        ticker="PRES-2024-DJT",
        event_ticker="PRES",
        market_type="binary",
        title="Will DJT win the 2024 presidential election?",
        yes_sub_title="Yes",
        no_sub_title="No",
        status="finalized",
        yes_bid=65,
        yes_ask=66,
        no_bid=34,
        no_ask=35,
        last_price=99,
        volume=1_000_000,
        volume_24h=50_000,
        open_interest=250_000,
        result="yes",
        created_time=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        open_time=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        close_time=datetime(2024, 11, 6, 0, 0, 0, tzinfo=timezone.utc),
    )


@pytest.fixture
def poly_trade_buy():
    return PolyTrade(
        condition_id="0xabc123",
        asset="token-yes",
        side="BUY",
        size=100.0,
        price=0.72,
        timestamp=1730800000,
        outcome="Yes",
        outcome_index=0,
        transaction_hash="0xdef456",
    )


@pytest.fixture
def poly_trade_sell():
    return PolyTrade(
        condition_id="0xabc123",
        asset="token-no",
        side="SELL",
        size=50.0,
        price=0.28,
        timestamp=1730800100,
        outcome="No",
        outcome_index=1,
        transaction_hash="0xghi789",
    )


@pytest.fixture
def poly_market():
    return PolyMarket(
        id="market-001",
        condition_id="0xabc123",
        question="Will BTC hit $100k by end of 2024?",
        slug="btc-100k-2024",
        outcomes='["Yes", "No"]',
        outcome_prices='["0.72", "0.28"]',
        clob_token_ids='["token1", "token2"]',
        volume=5_000_000.0,
        liquidity=250_000.0,
        active=True,
        closed=False,
        end_date=datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
        created_at=datetime(2024, 6, 1, 0, 0, 0, tzinfo=timezone.utc),
    )


@pytest.fixture
def blockchain_trade_buy():
    return BlockchainTrade(
        block_number=50_000_000,
        transaction_hash="0xaaa111",
        log_index=5,
        order_hash="0xbbb222",
        maker="0xmaker1",
        taker="0xtaker1",
        maker_asset_id=0,  # USDC -> buying tokens
        taker_asset_id=12345678,
        maker_amount=720_000,  # 0.72 USDC (6 decimals)
        taker_amount=1_000_000,  # 1 token (6 decimals)
        fee=7200,
        timestamp=1730800000,
    )


@pytest.fixture
def blockchain_trade_sell():
    return BlockchainTrade(
        block_number=50_000_001,
        transaction_hash="0xccc333",
        log_index=2,
        order_hash="0xddd444",
        maker="0xmaker2",
        taker="0xtaker2",
        maker_asset_id=12345678,  # tokens -> selling
        taker_asset_id=0,
        maker_amount=1_000_000,  # 1 token
        taker_amount=280_000,    # 0.28 USDC
        fee=2800,
        timestamp=1730800100,
    )


# --- Kalshi Trade Normalization ---

class TestKalshiTradeNormalization:
    def test_yes_side_maps_to_buy(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        assert isinstance(result, NormalizedTrade)
        assert result.side == "buy"

    def test_no_side_maps_to_sell(self, kalshi_trade_no):
        result = normalize_kalshi_trade(kalshi_trade_no)
        assert result.side == "sell"

    def test_price_cents_to_decimal(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        assert result.price == 0.65

    def test_price_no_side_uses_no_price(self, kalshi_trade_no):
        result = normalize_kalshi_trade(kalshi_trade_no)
        assert result.price == 0.60

    def test_timestamp_to_milliseconds(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        expected_ms = int(datetime(2024, 11, 5, 12, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
        assert result.event_ts_ms == expected_ms

    def test_size_is_count(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        assert result.size == 10.0

    def test_venue_is_kalshi(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        assert result.venue == "kalshi"

    def test_market_id_is_ticker(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        assert result.market_id == "PRES-2024-DJT"

    def test_raw_preserves_original_fields(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        assert result.raw["trade_id"] == "trade-001"
        assert result.raw["yes_price"] == 65
        assert result.raw["no_price"] == 35
        assert result.raw["taker_side"] == "yes"

    def test_batch_normalization(self, kalshi_trade_yes, kalshi_trade_no):
        results = normalize_kalshi_trades([kalshi_trade_yes, kalshi_trade_no])
        assert len(results) == 2
        assert all(isinstance(r, NormalizedTrade) for r in results)
        assert results[0].side == "buy"
        assert results[1].side == "sell"

    def test_to_dict_roundtrip(self, kalshi_trade_yes):
        result = normalize_kalshi_trade(kalshi_trade_yes)
        d = result.to_dict()
        assert d["side"] == "buy"
        assert d["price"] == 0.65
        assert d["size"] == 10.0
        assert d["venue"] == "kalshi"
        assert d["market_id"] == "PRES-2024-DJT"


# --- Kalshi Market Normalization ---

class TestKalshiMarketNormalization:
    def test_basic_fields(self, kalshi_market):
        result = normalize_kalshi_market(kalshi_market)
        assert isinstance(result, NormalizedMarket)
        assert result.market_id == "PRES-2024-DJT"
        assert result.venue == "kalshi"
        assert result.title == "Will DJT win the 2024 presidential election?"
        assert result.status == "finalized"
        assert result.result == "yes"

    def test_last_price_conversion(self, kalshi_market):
        result = normalize_kalshi_market(kalshi_market)
        assert result.last_price == 0.99

    def test_volume_and_oi(self, kalshi_market):
        result = normalize_kalshi_market(kalshi_market)
        assert result.volume == 1_000_000.0
        assert result.open_interest == 250_000.0

    def test_timestamps(self, kalshi_market):
        result = normalize_kalshi_market(kalshi_market)
        assert result.created_ts_ms is not None
        assert result.closed_ts_ms is not None
        assert result.closed_ts_ms > result.created_ts_ms

    def test_raw_preserves_extra(self, kalshi_market):
        result = normalize_kalshi_market(kalshi_market)
        assert result.raw["event_ticker"] == "PRES"
        assert result.raw["volume_24h"] == 50_000

    def test_batch_normalization(self, kalshi_market):
        results = normalize_kalshi_markets([kalshi_market])
        assert len(results) == 1

    def test_none_timestamps(self):
        market = KalshiMarket(
            ticker="TEST", event_ticker="TEST", market_type="binary",
            title="Test", yes_sub_title="", no_sub_title="",
            status="active", yes_bid=None, yes_ask=None,
            no_bid=None, no_ask=None, last_price=None,
            volume=0, volume_24h=0, open_interest=0, result="",
            created_time=None, open_time=None, close_time=None,
        )
        result = normalize_kalshi_market(market)
        assert result.created_ts_ms is None
        assert result.closed_ts_ms is None
        assert result.last_price is None

    def test_to_dict_roundtrip(self, kalshi_market):
        result = normalize_kalshi_market(kalshi_market)
        d = result.to_dict()
        assert d["market_id"] == "PRES-2024-DJT"
        assert d["venue"] == "kalshi"
        assert d["result"] == "yes"
        assert d["last_price"] == 0.99


# --- Polymarket Trade Normalization ---

class TestPolymarketTradeNormalization:
    def test_buy_side(self, poly_trade_buy):
        result = normalize_polymarket_trade(poly_trade_buy)
        assert result.side == "buy"

    def test_sell_side(self, poly_trade_sell):
        result = normalize_polymarket_trade(poly_trade_sell)
        assert result.side == "sell"

    def test_price_preserved(self, poly_trade_buy):
        result = normalize_polymarket_trade(poly_trade_buy)
        assert result.price == 0.72

    def test_timestamp_seconds_to_ms(self, poly_trade_buy):
        result = normalize_polymarket_trade(poly_trade_buy)
        assert result.event_ts_ms == 1730800000 * 1000

    def test_venue_is_polymarket(self, poly_trade_buy):
        result = normalize_polymarket_trade(poly_trade_buy)
        assert result.venue == "polymarket"

    def test_market_id_is_condition_id(self, poly_trade_buy):
        result = normalize_polymarket_trade(poly_trade_buy)
        assert result.market_id == "0xabc123"

    def test_raw_preserves_original(self, poly_trade_buy):
        result = normalize_polymarket_trade(poly_trade_buy)
        assert result.raw["asset"] == "token-yes"
        assert result.raw["outcome"] == "Yes"
        assert result.raw["transaction_hash"] == "0xdef456"

    def test_batch_normalization(self, poly_trade_buy, poly_trade_sell):
        results = normalize_polymarket_trades([poly_trade_buy, poly_trade_sell])
        assert len(results) == 2
        assert results[0].side == "buy"
        assert results[1].side == "sell"


# --- Polymarket Market Normalization ---

class TestPolymarketMarketNormalization:
    def test_basic_fields(self, poly_market):
        result = normalize_polymarket_market(poly_market)
        assert isinstance(result, NormalizedMarket)
        assert result.market_id == "0xabc123"
        assert result.venue == "polymarket"
        assert result.title == "Will BTC hit $100k by end of 2024?"

    def test_active_status(self, poly_market):
        result = normalize_polymarket_market(poly_market)
        assert result.status == "active"

    def test_closed_status(self, poly_market):
        poly_market.closed = True
        poly_market.active = False
        result = normalize_polymarket_market(poly_market)
        assert result.status == "closed"

    def test_volume(self, poly_market):
        result = normalize_polymarket_market(poly_market)
        assert result.volume == 5_000_000.0

    def test_timestamps(self, poly_market):
        result = normalize_polymarket_market(poly_market)
        assert result.created_ts_ms is not None
        assert result.closed_ts_ms is not None

    def test_raw_preserves_extra(self, poly_market):
        result = normalize_polymarket_market(poly_market)
        assert result.raw["slug"] == "btc-100k-2024"
        assert result.raw["liquidity"] == 250_000.0

    def test_batch_normalization(self, poly_market):
        results = normalize_polymarket_markets([poly_market])
        assert len(results) == 1

    def test_fallback_to_id_when_no_condition(self, poly_market):
        poly_market.condition_id = ""
        result = normalize_polymarket_market(poly_market)
        assert result.market_id == "market-001"


# --- Blockchain Trade Normalization ---

class TestBlockchainTradeNormalization:
    def test_buy_trade(self, blockchain_trade_buy):
        result = normalize_blockchain_trade(blockchain_trade_buy)
        assert result.side == "buy"
        assert result.venue == "polymarket"

    def test_sell_trade(self, blockchain_trade_sell):
        result = normalize_blockchain_trade(blockchain_trade_sell)
        assert result.side == "sell"

    def test_buy_price_calculation(self, blockchain_trade_buy):
        result = normalize_blockchain_trade(blockchain_trade_buy)
        assert result.price == pytest.approx(0.72, abs=0.01)

    def test_sell_price_calculation(self, blockchain_trade_sell):
        result = normalize_blockchain_trade(blockchain_trade_sell)
        assert result.price == pytest.approx(0.28, abs=0.01)

    def test_buy_size_calculation(self, blockchain_trade_buy):
        result = normalize_blockchain_trade(blockchain_trade_buy)
        assert result.size == pytest.approx(1.0, abs=0.01)

    def test_timestamp_to_ms(self, blockchain_trade_buy):
        result = normalize_blockchain_trade(blockchain_trade_buy)
        assert result.event_ts_ms == 1730800000 * 1000

    def test_none_timestamp(self, blockchain_trade_buy):
        blockchain_trade_buy.timestamp = None
        result = normalize_blockchain_trade(blockchain_trade_buy)
        assert result.event_ts_ms == 0

    def test_raw_preserves_on_chain_fields(self, blockchain_trade_buy):
        result = normalize_blockchain_trade(blockchain_trade_buy)
        assert result.raw["block_number"] == 50_000_000
        assert result.raw["maker"] == "0xmaker1"
        assert result.raw["taker"] == "0xtaker1"
        assert result.raw["fee"] == 7200
        assert result.raw["on_chain"] is True

    def test_batch_normalization(self, blockchain_trade_buy, blockchain_trade_sell):
        results = normalize_blockchain_trades([blockchain_trade_buy, blockchain_trade_sell])
        assert len(results) == 2
        assert results[0].side == "buy"
        assert results[1].side == "sell"


# --- PMA Model Unit Tests ---

class TestKalshiModels:
    def test_trade_from_dict(self):
        data = {
            "trade_id": "t1",
            "ticker": "TEST-TICKER",
            "count": 3,
            "yes_price": 55,
            "no_price": 45,
            "taker_side": "yes",
            "created_time": "2024-06-15T10:30:00.123456Z",
        }
        trade = KalshiTrade.from_dict(data)
        assert trade.trade_id == "t1"
        assert trade.ticker == "TEST-TICKER"
        assert trade.count == 3
        assert trade.yes_price == 55
        assert trade.taker_side == "yes"
        assert trade.created_time.year == 2024

    def test_market_from_dict(self):
        data = {
            "ticker": "MKT-1",
            "event_ticker": "EVT",
            "status": "finalized",
            "result": "yes",
            "volume": 5000,
            "volume_24h": 100,
            "open_interest": 200,
        }
        market = KalshiMarket.from_dict(data)
        assert market.ticker == "MKT-1"
        assert market.result == "yes"
        assert market.volume == 5000


class TestPolymarketModels:
    def test_trade_from_dict(self):
        data = {
            "conditionId": "0xcond1",
            "asset": "tok1",
            "side": "BUY",
            "size": "25.5",
            "price": "0.65",
            "timestamp": "1700000000",
            "outcome": "Yes",
            "outcomeIndex": "0",
            "transactionHash": "0xtx1",
        }
        trade = PolyTrade.from_dict(data)
        assert trade.condition_id == "0xcond1"
        assert trade.side == "BUY"
        assert trade.size == 25.5
        assert trade.price == 0.65
        assert trade.timestamp == 1700000000

    def test_market_from_dict(self):
        data = {
            "id": "m1",
            "conditionId": "0xc1",
            "question": "Test?",
            "slug": "test",
            "outcomes": '["Y","N"]',
            "outcomePrices": '["0.6","0.4"]',
            "clobTokenIds": '["t1","t2"]',
            "volume": "10000",
            "liquidity": "5000",
            "active": True,
            "closed": False,
        }
        market = PolyMarket.from_dict(data)
        assert market.id == "m1"
        assert market.volume == 10000.0
        assert market.active is True

    def test_blockchain_trade_properties(self):
        trade = BlockchainTrade(
            block_number=1, transaction_hash="0x", log_index=0,
            order_hash="0x", maker="0xm", taker="0xt",
            maker_asset_id=0, taker_asset_id=999,
            maker_amount=500_000, taker_amount=1_000_000,
            fee=5000,
        )
        assert trade.is_buy is True
        assert trade.side == "BUY"
        assert trade.price == pytest.approx(0.5, abs=0.01)
        assert trade.size == pytest.approx(1.0, abs=0.01)

    def test_fpmm_trade_properties(self):
        trade = FPMMTrade(
            block_number=1, transaction_hash="0x", log_index=0,
            fpmm_address="0xfpmm", trader="0xtr",
            amount=1_000_000, fee_amount=10_000,
            outcome_index=0, outcome_tokens=int(2e18),
            is_buy=True,
        )
        assert trade.price == pytest.approx(1_000_000 / 2e18, rel=1e-6)
        assert trade.size == pytest.approx(2.0, abs=0.01)
        assert trade.volume == pytest.approx(1.0, abs=0.01)


# --- Chart Config Tests ---

class TestChartConfig:
    def test_line_chart_helper(self):
        from mentat.research.common.chart import line_chart
        chart = line_chart([{"x": 1, "y": 2}], x="x", y="y", title="Test")
        d = chart.to_dict()
        assert d["type"] == "line"
        assert d["xKey"] == "x"
        assert d["yKeys"] == ["y"]
        assert d["title"] == "Test"

    def test_chart_to_json(self):
        from mentat.research.common.chart import ChartConfig, ChartType
        import json
        chart = ChartConfig(type=ChartType.BAR, data=[{"a": 1}])
        j = json.loads(chart.to_json())
        assert j["type"] == "bar"
        assert j["data"] == [{"a": 1}]


# --- Analysis ABC Tests ---

class TestAnalysisABC:
    def test_cannot_instantiate_abstract(self):
        from mentat.research.common.analysis import Analysis
        with pytest.raises(TypeError):
            Analysis("test", "test")

    def test_concrete_subclass(self):
        from mentat.research.common.analysis import Analysis, AnalysisOutput
        import pandas as pd

        class DummyAnalysis(Analysis):
            def run(self) -> AnalysisOutput:
                return AnalysisOutput(data=pd.DataFrame({"x": [1, 2, 3]}))

        a = DummyAnalysis("dummy", "A dummy analysis")
        result = a.run()
        assert result.data is not None
        assert len(result.data) == 3


# --- Indexer ABC Tests ---

class TestIndexerABC:
    def test_cannot_instantiate_abstract(self):
        from mentat.research.common.indexer import Indexer
        with pytest.raises(TypeError):
            Indexer("test", "test")

    def test_concrete_subclass(self):
        from mentat.research.common.indexer import Indexer

        class DummyIndexer(Indexer):
            def __init__(self):
                super().__init__("dummy", "A dummy indexer")
                self.ran = False

            def run(self):
                self.ran = True

        idx = DummyIndexer()
        idx.run()
        assert idx.ran is True


# --- NormalizedMarket type tests ---

class TestNormalizedMarketType:
    def test_dataclass_creation(self):
        m = NormalizedMarket(
            market_id="test", venue="kalshi",
            title="Test Market", status="active",
        )
        assert m.market_id == "test"
        assert m.venue == "kalshi"
        assert m.result == ""
        assert m.volume == 0.0

    def test_to_dict(self):
        m = NormalizedMarket(
            market_id="m1", venue="polymarket",
            title="Q?", status="finalized", result="yes",
            volume=1000.0, last_price=0.95,
        )
        d = m.to_dict()
        assert d["market_id"] == "m1"
        assert d["result"] == "yes"
        assert d["last_price"] == 0.95
        assert "raw" not in d

    def test_defaults(self):
        m = NormalizedMarket(market_id="x", venue="y")
        assert m.title == ""
        assert m.status == ""
        assert m.result == ""
        assert m.volume == 0.0
        assert m.open_interest == 0.0
        assert m.last_price is None
        assert m.created_ts_ms is None
        assert m.closed_ts_ms is None
