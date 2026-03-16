# Tests for block timestamp resolver, FPMM indexer, and FPMM normalization.

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from mentat.research.indexers.polymarket.models import BlockchainTrade, FPMMTrade


# ---------------------------------------------------------------------------
# Block timestamp resolver
# ---------------------------------------------------------------------------

from mentat.research.indexers.polymarket.blocks import BlockTimestampResolver


class TestBlockTimestampResolverMemory:
    """In-memory cache behaviour (no disk persistence)."""

    def test_resolve_calls_fn(self):
        calls = []

        def fake_resolve(block: int) -> int:
            calls.append(block)
            return 1_700_000_000 + block

        resolver = BlockTimestampResolver(resolve_fn=fake_resolve, cache_path=None)
        ts = resolver.resolve(100)
        assert ts == 1_700_000_100
        assert calls == [100]

    def test_resolve_caches_in_memory(self):
        calls = []

        def fake_resolve(block: int) -> int:
            calls.append(block)
            return 1_700_000_000

        resolver = BlockTimestampResolver(resolve_fn=fake_resolve, cache_path=None)
        resolver.resolve(50)
        resolver.resolve(50)  # should hit cache
        assert len(calls) == 1

    def test_bulk_resolve_deduplicates(self):
        calls = []

        def fake_resolve(block: int) -> int:
            calls.append(block)
            return block * 10

        resolver = BlockTimestampResolver(resolve_fn=fake_resolve, cache_path=None)
        result = resolver.bulk_resolve([1, 2, 1, 3, 2])
        assert result == {1: 10, 2: 20, 1: 10, 3: 30, 2: 20}
        assert sorted(calls) == [1, 2, 3]

    def test_lru_eviction(self):
        calls = []

        def fake_resolve(block: int) -> int:
            calls.append(block)
            return block

        resolver = BlockTimestampResolver(
            resolve_fn=fake_resolve, cache_path=None, lru_maxsize=3,
        )
        for i in range(5):
            resolver.resolve(i)

        assert len(calls) == 5
        # Blocks 0, 1 should have been evicted; re-resolve them
        resolver.resolve(0)
        assert calls.count(0) == 2  # called again after eviction

    def test_negative_block_raises(self):
        resolver = BlockTimestampResolver(resolve_fn=lambda b: 0, cache_path=None)
        with pytest.raises(ValueError, match="non-negative"):
            resolver.resolve(-1)


class TestBlockTimestampResolverDisk:
    """Disk persistence tests."""

    def test_persist_and_reload(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "blocks.json"
            calls = []

            def fake_resolve(block: int) -> int:
                calls.append(block)
                return block * 100

            r1 = BlockTimestampResolver(
                resolve_fn=fake_resolve, cache_path=cache_path,
            )
            r1.resolve(42)
            assert cache_path.exists()

            # New resolver reads from disk — no RPC call needed
            calls.clear()
            r2 = BlockTimestampResolver(
                resolve_fn=fake_resolve, cache_path=cache_path,
            )
            ts = r2.resolve(42)
            assert ts == 4200
            assert calls == []  # served from disk

    def test_corrupt_cache_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "blocks.json"
            cache_path.write_text("not json!", encoding="utf-8")

            resolver = BlockTimestampResolver(
                resolve_fn=lambda b: b, cache_path=cache_path,
            )
            # Should warn and continue with empty cache
            ts = resolver.resolve(10)
            assert ts == 10


class TestResolveTradesIntegration:
    """resolve_trades fills in timestamps on BlockchainTrade objects."""

    def test_fills_none_timestamps(self):
        trades = [
            BlockchainTrade(
                block_number=100, transaction_hash="0x1", log_index=0,
                order_hash="0xh", maker="0xm", taker="0xt",
                maker_asset_id=0, taker_asset_id=1,
                maker_amount=1000, taker_amount=500, fee=10,
                timestamp=None,
            ),
            BlockchainTrade(
                block_number=200, transaction_hash="0x2", log_index=0,
                order_hash="0xh2", maker="0xm", taker="0xt",
                maker_asset_id=0, taker_asset_id=1,
                maker_amount=2000, taker_amount=1000, fee=20,
                timestamp=None,
            ),
        ]

        resolver = BlockTimestampResolver(
            resolve_fn=lambda b: 1_700_000_000 + b, cache_path=None,
        )
        result = resolver.resolve_trades(trades)

        assert result is trades  # mutated in place
        assert trades[0].timestamp == 1_700_000_100
        assert trades[1].timestamp == 1_700_000_200

    def test_skips_already_timestamped(self):
        trades = [
            BlockchainTrade(
                block_number=100, transaction_hash="0x1", log_index=0,
                order_hash="0xh", maker="0xm", taker="0xt",
                maker_asset_id=0, taker_asset_id=1,
                maker_amount=1000, taker_amount=500, fee=10,
                timestamp=999,  # already set
            ),
        ]
        calls = []
        resolver = BlockTimestampResolver(
            resolve_fn=lambda b: (calls.append(b), b)[1],  # type: ignore[return-value]
            cache_path=None,
        )
        resolver.resolve_trades(trades)
        assert trades[0].timestamp == 999  # unchanged
        assert calls == []  # no RPC calls

    def test_deduplicates_across_trades(self):
        """Trades sharing the same block get one RPC call."""
        trades = [
            BlockchainTrade(
                block_number=100, transaction_hash=f"0x{i}", log_index=i,
                order_hash="0xh", maker="0xm", taker="0xt",
                maker_asset_id=0, taker_asset_id=1,
                maker_amount=1000, taker_amount=500, fee=10,
                timestamp=None,
            )
            for i in range(5)
        ]
        calls = []

        def fake_resolve(b: int) -> int:
            calls.append(b)
            return b * 10

        resolver = BlockTimestampResolver(resolve_fn=fake_resolve, cache_path=None)
        resolver.resolve_trades(trades)

        assert len(calls) == 1  # all same block
        assert all(t.timestamp == 1000 for t in trades)


# ---------------------------------------------------------------------------
# FPMM Trade model properties
# ---------------------------------------------------------------------------


class TestFPMMTradeModel:
    def test_price_calculation(self):
        trade = FPMMTrade(
            block_number=1, transaction_hash="0x1", log_index=0,
            fpmm_address="0xfpmm", trader="0xtrader",
            amount=1_000_000, fee_amount=50_000,
            outcome_index=0, outcome_tokens=2_000_000, is_buy=True,
        )
        assert trade.price == pytest.approx(0.5)

    def test_size_18_decimals(self):
        trade = FPMMTrade(
            block_number=1, transaction_hash="0x1", log_index=0,
            fpmm_address="0xfpmm", trader="0xtrader",
            amount=1_000_000, fee_amount=50_000,
            outcome_index=0, outcome_tokens=1_000_000_000_000_000_000,
            is_buy=True,
        )
        assert trade.size == pytest.approx(1.0)

    def test_volume_6_decimals(self):
        trade = FPMMTrade(
            block_number=1, transaction_hash="0x1", log_index=0,
            fpmm_address="0xfpmm", trader="0xtrader",
            amount=5_000_000, fee_amount=50_000,
            outcome_index=0, outcome_tokens=10_000_000, is_buy=True,
        )
        assert trade.volume == pytest.approx(5.0)

    def test_zero_outcome_tokens_price(self):
        trade = FPMMTrade(
            block_number=1, transaction_hash="0x1", log_index=0,
            fpmm_address="0xfpmm", trader="0xtrader",
            amount=1_000_000, fee_amount=0,
            outcome_index=0, outcome_tokens=0, is_buy=True,
        )
        assert trade.price == 0.0


# ---------------------------------------------------------------------------
# FPMM normalization
# ---------------------------------------------------------------------------

from mentat.research.adapters.normalize import normalize_fpmm_trade, normalize_fpmm_trades


class TestFPMMNormalization:
    def _make_fpmm_trade(self, **kwargs: Any) -> FPMMTrade:
        defaults = dict(
            block_number=50_000_000, transaction_hash="0xfpmm_tx",
            log_index=0, fpmm_address="0xfpmm_contract",
            trader="0xtrader", amount=1_000_000, fee_amount=50_000,
            outcome_index=0, outcome_tokens=2_000_000, is_buy=True,
            timestamp=1_700_000_000,
        )
        defaults.update(kwargs)
        return FPMMTrade(**defaults)

    def test_buy_side(self):
        t = self._make_fpmm_trade(is_buy=True)
        nt = normalize_fpmm_trade(t)
        assert nt.side == "buy"

    def test_sell_side(self):
        t = self._make_fpmm_trade(is_buy=False)
        nt = normalize_fpmm_trade(t)
        assert nt.side == "sell"

    def test_timestamp_ms(self):
        t = self._make_fpmm_trade(timestamp=1_700_000_000)
        nt = normalize_fpmm_trade(t)
        assert nt.event_ts_ms == 1_700_000_000_000

    def test_none_timestamp(self):
        t = self._make_fpmm_trade(timestamp=None)
        nt = normalize_fpmm_trade(t)
        assert nt.event_ts_ms == 0

    def test_market_id_is_fpmm_address(self):
        t = self._make_fpmm_trade(fpmm_address="0xMyFPMM")
        nt = normalize_fpmm_trade(t)
        assert nt.market_id == "0xMyFPMM"

    def test_venue_is_polymarket(self):
        t = self._make_fpmm_trade()
        nt = normalize_fpmm_trade(t)
        assert nt.venue == "polymarket"

    def test_raw_has_on_chain_flag(self):
        t = self._make_fpmm_trade()
        nt = normalize_fpmm_trade(t)
        assert nt.raw["on_chain"] is True

    def test_raw_has_legacy_fpmm_flag(self):
        t = self._make_fpmm_trade()
        nt = normalize_fpmm_trade(t)
        assert nt.raw["legacy_fpmm"] is True

    def test_raw_has_fee_amount(self):
        t = self._make_fpmm_trade(fee_amount=75_000)
        nt = normalize_fpmm_trade(t)
        assert nt.raw["fee_amount"] == 75_000

    def test_raw_has_trader(self):
        t = self._make_fpmm_trade(trader="0xABC")
        nt = normalize_fpmm_trade(t)
        assert nt.raw["trader"] == "0xABC"

    def test_batch_normalize(self):
        trades = [self._make_fpmm_trade() for _ in range(5)]
        normalized = normalize_fpmm_trades(trades)
        assert len(normalized) == 5
        assert all(n.venue == "polymarket" for n in normalized)
        assert all(n.raw["legacy_fpmm"] is True for n in normalized)


# ---------------------------------------------------------------------------
# ParquetStorage.read()
# ---------------------------------------------------------------------------

from mentat.research.common.storage import ParquetStorage


class TestParquetStorageRead:
    def test_read_missing_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = ParquetStorage(tmpdir)
            result = storage.read("nonexistent/subdir")
            assert result is None

    def test_read_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = ParquetStorage(tmpdir)
            subdir = Path(tmpdir) / "empty_subdir"
            subdir.mkdir()
            result = storage.read("empty_subdir")
            assert result is None

    def test_read_single_parquet(self):
        import pandas as pd

        with tempfile.TemporaryDirectory() as tmpdir:
            storage = ParquetStorage(tmpdir)
            subdir = Path(tmpdir) / "test_data"
            subdir.mkdir()

            df = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
            df.to_parquet(subdir / "chunk_0.parquet")

            result = storage.read("test_data")
            assert result is not None
            assert len(result) == 3
            assert list(result.columns) == ["a", "b"]

    def test_read_multiple_parquets(self):
        import pandas as pd

        with tempfile.TemporaryDirectory() as tmpdir:
            storage = ParquetStorage(tmpdir)
            subdir = Path(tmpdir) / "multi"
            subdir.mkdir()

            for i in range(3):
                df = pd.DataFrame({"val": [i * 10 + j for j in range(5)]})
                df.to_parquet(subdir / f"chunk_{i}.parquet")

            result = storage.read("multi")
            assert result is not None
            assert len(result) == 15


# ---------------------------------------------------------------------------
# FPMM indexer module constants
# ---------------------------------------------------------------------------


class TestFPMMIndexerConstants:
    def test_event_topics_are_hex(self):
        from mentat.research.indexers.polymarket.fpmm import FPMM_BUY_TOPIC, FPMM_SELL_TOPIC
        assert FPMM_BUY_TOPIC.startswith("0x")
        assert FPMM_SELL_TOPIC.startswith("0x")
        assert len(FPMM_BUY_TOPIC) == 66  # 0x + 64 hex chars
        assert len(FPMM_SELL_TOPIC) == 66

    def test_abi_structure(self):
        from mentat.research.indexers.polymarket.fpmm import FPMM_BUY_ABI, FPMM_SELL_ABI

        assert FPMM_BUY_ABI["name"] == "FPMMBuy"
        assert FPMM_BUY_ABI["type"] == "event"
        assert len(FPMM_BUY_ABI["inputs"]) == 5

        assert FPMM_SELL_ABI["name"] == "FPMMSell"
        assert FPMM_SELL_ABI["type"] == "event"
        assert len(FPMM_SELL_ABI["inputs"]) == 5

    def test_indexer_instantiation_requires_web3(self):
        """FPMMTradesIndexer should import but run() requires web3."""
        from mentat.research.indexers.polymarket.fpmm import FPMMTradesIndexer
        # Can instantiate (web3 not needed until run())
        idx = FPMMTradesIndexer(data_dir="/tmp/test_fpmm", rpc_url="http://fake")
        assert idx.name == "polymarket_fpmm_trades"
