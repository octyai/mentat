# Tests for the on-chain attribution bridge.

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from mentat.research.attribution_bridge import (
    USDC_DECIMALS,
    USDC_SCALE,
    compute_fee_accuracy,
    enrich_trade_with_onchain_fee,
    enrich_trades_with_onchain_fees,
    onchain_fee_usdc,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@dataclass
class FakeNormalizedTrade:
    """Minimal stand-in for NormalizedTrade with raw dict."""
    raw: dict[str, Any]


def _make_blockchain_trade(
    tx_hash: str = "0xabc",
    fee: int = 1_500_000,  # 1.5 USDC
    maker: str = "0xmaker",
    taker: str = "0xtaker",
) -> FakeNormalizedTrade:
    return FakeNormalizedTrade(raw={
        "on_chain": True,
        "transaction_hash": tx_hash,
        "fee": fee,
        "maker": maker,
        "taker": taker,
        "block_number": 50_000_000,
    })


def _make_trade(
    trade_id: str = "t1",
    fee: float = 2.0,
    tx_hash: str = "0xabc",
) -> dict[str, Any]:
    return {
        "trade_id": trade_id,
        "side": "buy",
        "price": 0.55,
        "size": 100,
        "fee": fee,
        "settlement_price": 0.60,
        "realized_pnl": 5.0,
        "venue": "polymarket",
        "market_id": "cond123",
        "transaction_hash": tx_hash,
    }


# ---------------------------------------------------------------------------
# USDC conversion
# ---------------------------------------------------------------------------


class TestOnchainFeeUsdc:
    def test_basic_conversion(self):
        assert onchain_fee_usdc(1_500_000) == 1.5

    def test_zero(self):
        assert onchain_fee_usdc(0) == 0.0

    def test_one_unit(self):
        assert onchain_fee_usdc(1) == 1e-6

    def test_large_fee(self):
        # 1000 USDC
        assert onchain_fee_usdc(1_000_000_000) == 1000.0

    def test_scale_constant(self):
        assert USDC_SCALE == 10 ** USDC_DECIMALS == 1_000_000


# ---------------------------------------------------------------------------
# Single trade enrichment
# ---------------------------------------------------------------------------


class TestEnrichTradeWithOnchainFee:
    def test_match_by_tx_hash(self):
        trade = _make_trade(tx_hash="0xabc")
        bt = _make_blockchain_trade(tx_hash="0xabc", fee=2_000_000)
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee"] == 2.0  # 2_000_000 / 1e6
        assert result["fee_source"] == "on_chain"
        assert result["onchain_maker"] == "0xmaker"
        assert result["onchain_taker"] == "0xtaker"

    def test_no_match_returns_estimated(self):
        trade = _make_trade(tx_hash="0xabc")
        bt = _make_blockchain_trade(tx_hash="0xdifferent")
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee"] == 2.0  # original estimated fee
        assert result["fee_source"] == "estimated"

    def test_empty_blockchain_trades(self):
        trade = _make_trade()
        result = enrich_trade_with_onchain_fee(trade, [])

        assert result["fee_source"] == "estimated"
        assert result["fee"] == 2.0

    def test_non_onchain_trades_skipped(self):
        trade = _make_trade(tx_hash="0xabc")
        bt = FakeNormalizedTrade(raw={
            "on_chain": False,
            "transaction_hash": "0xabc",
            "fee": 9_999_999,
        })
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee_source"] == "estimated"

    def test_zero_fee_not_enriched(self):
        """If on-chain fee is 0, don't replace the estimated fee."""
        trade = _make_trade(tx_hash="0xabc")
        bt = _make_blockchain_trade(tx_hash="0xabc", fee=0)
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee_source"] == "estimated"

    def test_no_tx_hash_or_market_id(self):
        trade = {"trade_id": "t1", "fee": 1.0}
        bt = _make_blockchain_trade()
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee_source"] == "estimated"

    def test_tx_hash_key_alias(self):
        """tx_hash key alias should also work."""
        trade = {"trade_id": "t1", "fee": 1.0, "tx_hash": "0xabc", "market_id": "m1"}
        bt = _make_blockchain_trade(tx_hash="0xabc", fee=500_000)
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee"] == 0.5
        assert result["fee_source"] == "on_chain"

    def test_does_not_mutate_original(self):
        trade = _make_trade()
        original_fee = trade["fee"]
        bt = _make_blockchain_trade(tx_hash="0xabc", fee=3_000_000)
        enrich_trade_with_onchain_fee(trade, [bt])

        assert trade["fee"] == original_fee

    def test_first_match_wins(self):
        trade = _make_trade(tx_hash="0xabc")
        bt1 = _make_blockchain_trade(tx_hash="0xabc", fee=1_000_000)
        bt2 = _make_blockchain_trade(tx_hash="0xabc", fee=2_000_000)
        result = enrich_trade_with_onchain_fee(trade, [bt1, bt2])

        assert result["fee"] == 1.0  # first match

    def test_raw_as_none_skipped(self):
        """If a blockchain trade has raw=None, it should be skipped."""
        trade = _make_trade(tx_hash="0xabc")
        bt = FakeNormalizedTrade(raw=None)  # type: ignore[arg-type]
        result = enrich_trade_with_onchain_fee(trade, [bt])

        assert result["fee_source"] == "estimated"


# ---------------------------------------------------------------------------
# Batch enrichment
# ---------------------------------------------------------------------------


class TestEnrichTradesWithOnchainFees:
    def test_batch_all_matched(self):
        trades = [
            _make_trade("t1", fee=1.0, tx_hash="0x1"),
            _make_trade("t2", fee=2.0, tx_hash="0x2"),
        ]
        bts = [
            _make_blockchain_trade(tx_hash="0x1", fee=1_100_000),
            _make_blockchain_trade(tx_hash="0x2", fee=2_200_000),
        ]
        enriched, matched = enrich_trades_with_onchain_fees(trades, bts)

        assert matched == 2
        assert len(enriched) == 2
        assert enriched[0]["fee"] == 1.1
        assert enriched[1]["fee"] == 2.2

    def test_batch_partial_match(self):
        trades = [
            _make_trade("t1", fee=1.0, tx_hash="0x1"),
            _make_trade("t2", fee=2.0, tx_hash="0xunmatched"),
        ]
        bts = [_make_blockchain_trade(tx_hash="0x1", fee=1_100_000)]
        enriched, matched = enrich_trades_with_onchain_fees(trades, bts)

        assert matched == 1
        assert enriched[0]["fee_source"] == "on_chain"
        assert enriched[1]["fee_source"] == "estimated"

    def test_batch_no_matches(self):
        trades = [_make_trade("t1", tx_hash="0xnone")]
        enriched, matched = enrich_trades_with_onchain_fees(trades, [])

        assert matched == 0
        assert enriched[0]["fee_source"] == "estimated"

    def test_empty_trades(self):
        enriched, matched = enrich_trades_with_onchain_fees([], [])
        assert matched == 0
        assert enriched == []


# ---------------------------------------------------------------------------
# Fee accuracy metrics
# ---------------------------------------------------------------------------


class TestComputeFeeAccuracy:
    def test_perfect_accuracy(self):
        """Estimated fee matches on-chain exactly."""
        trades = [_make_trade("t1", fee=1.5, tx_hash="0x1")]
        bts = [_make_blockchain_trade(tx_hash="0x1", fee=1_500_000)]
        metrics = compute_fee_accuracy(trades, bts)

        assert metrics["n_matched"] == 1
        assert metrics["mean_absolute_error"] == pytest.approx(0.0, abs=1e-8)
        assert metrics["mean_relative_error"] == pytest.approx(0.0, abs=1e-8)

    def test_overestimated_fee(self):
        """Estimated fee is higher than actual."""
        trades = [_make_trade("t1", fee=2.0, tx_hash="0x1")]
        bts = [_make_blockchain_trade(tx_hash="0x1", fee=1_000_000)]  # 1.0 USDC
        metrics = compute_fee_accuracy(trades, bts)

        assert metrics["n_matched"] == 1
        assert metrics["mean_absolute_error"] == pytest.approx(1.0)
        assert metrics["total_estimated"] == 2.0
        assert metrics["total_onchain"] == 1.0

    def test_underestimated_fee(self):
        """Estimated fee is lower than actual."""
        trades = [_make_trade("t1", fee=0.5, tx_hash="0x1")]
        bts = [_make_blockchain_trade(tx_hash="0x1", fee=1_500_000)]
        metrics = compute_fee_accuracy(trades, bts)

        assert metrics["n_matched"] == 1
        assert metrics["mean_absolute_error"] == pytest.approx(1.0)

    def test_no_matches(self):
        trades = [_make_trade("t1", tx_hash="0xnone")]
        metrics = compute_fee_accuracy(trades, [])

        assert metrics["n_matched"] == 0
        assert metrics["mean_absolute_error"] is None
        assert metrics["mean_relative_error"] is None

    def test_multiple_trades_accuracy(self):
        trades = [
            _make_trade("t1", fee=1.0, tx_hash="0x1"),
            _make_trade("t2", fee=2.0, tx_hash="0x2"),
            _make_trade("t3", fee=3.0, tx_hash="0xno_match"),
        ]
        bts = [
            _make_blockchain_trade(tx_hash="0x1", fee=1_200_000),  # 1.2 USDC
            _make_blockchain_trade(tx_hash="0x2", fee=1_800_000),  # 1.8 USDC
        ]
        metrics = compute_fee_accuracy(trades, bts)

        assert metrics["n_matched"] == 2
        # |1.0 - 1.2| = 0.2, |2.0 - 1.8| = 0.2 → mean = 0.2
        assert metrics["mean_absolute_error"] == pytest.approx(0.2)
        assert metrics["total_estimated"] == 3.0
        assert metrics["total_onchain"] == 3.0

    def test_relative_error(self):
        trades = [_make_trade("t1", fee=1.0, tx_hash="0x1")]
        bts = [_make_blockchain_trade(tx_hash="0x1", fee=2_000_000)]  # 2.0 USDC
        metrics = compute_fee_accuracy(trades, bts)

        # |1.0 - 2.0| / 2.0 = 0.5
        assert metrics["mean_relative_error"] == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Integration with compute_trade_attribution
# ---------------------------------------------------------------------------


class TestAttributionIntegration:
    def test_enriched_trade_attribution_balance(self):
        """Enriched on-chain fee still produces balanced attribution."""
        from mentat.execution.attribution import compute_trade_attribution

        trade = _make_trade("t1", fee=2.0, tx_hash="0xabc")
        bt = _make_blockchain_trade(tx_hash="0xabc", fee=1_800_000)  # 1.8 USDC
        enriched = enrich_trade_with_onchain_fee(trade, [bt])

        attr = compute_trade_attribution(enriched, fair_value_at_signal=0.52)
        total = (
            attr.leader_alpha + attr.timing_slippage + attr.fee_drag
            + attr.regime_mismatch + attr.correlation_cost
        )
        assert abs(total - attr.realized_pnl) < 1e-6

    def test_fee_drag_uses_onchain_fee(self):
        """fee_drag should reflect the on-chain fee, not the estimated one."""
        from mentat.execution.attribution import compute_trade_attribution

        trade = _make_trade("t1", fee=5.0, tx_hash="0xabc")
        bt = _make_blockchain_trade(tx_hash="0xabc", fee=1_000_000)  # 1.0 USDC
        enriched = enrich_trade_with_onchain_fee(trade, [bt])

        attr = compute_trade_attribution(enriched)
        assert attr.fee_drag == pytest.approx(-1.0)  # on-chain fee, not estimated 5.0

    def test_unenriched_trade_uses_estimated_fee(self):
        """Without enrichment, fee_drag uses the original estimated fee."""
        from mentat.execution.attribution import compute_trade_attribution

        trade = _make_trade("t1", fee=3.0, tx_hash="0xno_match")
        attr = compute_trade_attribution(trade)
        assert attr.fee_drag == pytest.approx(-3.0)

    def test_enrichment_does_not_break_zero_fee(self):
        from mentat.execution.attribution import compute_trade_attribution

        trade = _make_trade("t1", fee=0.0, tx_hash="0xnone")
        attr = compute_trade_attribution(trade)
        assert attr.fee_drag == 0.0

        total = (
            attr.leader_alpha + attr.timing_slippage + attr.fee_drag
            + attr.regime_mismatch + attr.correlation_cost
        )
        assert abs(total - attr.realized_pnl) < 1e-6
