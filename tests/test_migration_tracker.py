"""Tests for mentat.polymarket.migration_tracker — unit tests for data models,
matching logic, and scoring.  No network calls or database required."""

import pytest

from mentat.polymarket.migration_tracker import (
    AliasRelation,
    AssetType,
    DestinationVenue,
    FleetGroup,
    FundTransfer,
    MigrationCandidate,
    MigrationScanResult,
    TransferMatcher,
    _alias_id,
    _EXCLUDED_DESTINATIONS,
    _KNOWN_BRIDGE_CONTRACTS,
    classify_destination,
)


# ---------------------------------------------------------------------------
# FundTransfer
# ---------------------------------------------------------------------------


def _make_transfer(
    from_addr: str = "0xaaaa",
    to_addr: str = "0xbbbb",
    amount_usd: float = 10_000.0,
    asset_type: AssetType = AssetType.USDC_E,
    timestamp: int = 1_700_000_000,
    **kw,
) -> FundTransfer:
    return FundTransfer(
        tx_hash=kw.get("tx_hash", "0xdead"),
        block_number=kw.get("block_number", 100),
        timestamp=timestamp,
        from_address=from_addr,
        to_address=to_addr,
        asset_type=asset_type,
        token_address="0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
        amount_raw=int(amount_usd * 1e6),
        amount_usd=amount_usd,
        token_id=kw.get("token_id"),
    )


def test_fund_transfer_to_dict():
    t = _make_transfer(amount_usd=5_000.0, token_id=42)
    d = t.to_dict()
    assert d["amount_usd"] == 5_000.0
    assert d["token_id"] == 42
    assert d["asset_type"] == "usdc_e"
    assert isinstance(d["amount_raw"], str)  # serialized as string


# ---------------------------------------------------------------------------
# TransferMatcher — grouping
# ---------------------------------------------------------------------------


class TestTransferMatcherGrouping:
    def test_filters_dust(self):
        m = TransferMatcher(min_transfer_usd=50.0, lookback_hours=999999)
        transfers = [
            _make_transfer(to_addr="0xbbbb", amount_usd=10.0),  # dust
            _make_transfer(to_addr="0xbbbb", amount_usd=100.0),
        ]
        groups = m.group_by_destination(transfers)
        assert "0xbbbb" in groups
        assert len(groups["0xbbbb"]) == 1  # only the $100 one

    def test_filters_excluded_destinations(self):
        m = TransferMatcher(lookback_hours=999999)
        transfers = [
            _make_transfer(to_addr=list(_EXCLUDED_DESTINATIONS)[0], amount_usd=1_000_000),
        ]
        groups = m.group_by_destination(transfers)
        assert len(groups) == 0

    def test_groups_by_destination(self):
        m = TransferMatcher(min_transfer_usd=10.0, lookback_hours=999999)
        transfers = [
            _make_transfer(to_addr="0xaaaa", amount_usd=500),
            _make_transfer(to_addr="0xbbbb", amount_usd=300),
            _make_transfer(to_addr="0xaaaa", amount_usd=200),
        ]
        groups = m.group_by_destination(transfers)
        assert len(groups) == 2
        assert len(groups["0xaaaa"]) == 2
        assert len(groups["0xbbbb"]) == 1

    def test_filters_old_transfers(self):
        m = TransferMatcher(lookback_hours=1)  # only last hour
        import time
        now = int(time.time())
        transfers = [
            _make_transfer(to_addr="0xbbbb", amount_usd=1000, timestamp=now - 7200),  # 2h ago
            _make_transfer(to_addr="0xbbbb", amount_usd=1000, timestamp=now - 100),  # recent
        ]
        groups = m.group_by_destination(transfers)
        assert len(groups.get("0xbbbb", [])) == 1


# ---------------------------------------------------------------------------
# TransferMatcher — scoring
# ---------------------------------------------------------------------------


class TestTransferMatcherScoring:
    def test_below_min_aggregate_returns_none(self):
        m = TransferMatcher(min_aggregate_usd=500, min_transfer_usd=10, lookback_hours=999999)
        transfers = [_make_transfer(amount_usd=100)]
        result = m.score_candidate("0xsrc", "0xdst", transfers)
        assert result is None

    def test_large_single_transfer_high_confidence(self):
        m = TransferMatcher(min_aggregate_usd=100, min_transfer_usd=10, lookback_hours=999999)
        import time
        now = int(time.time())
        transfers = [
            _make_transfer(amount_usd=50_000, timestamp=now - 3600),
        ]
        result = m.score_candidate(
            "0xsrc", "0xdst", transfers,
            source_portfolio_usd=100_000,
            is_polymarket_proxy=True,
            has_trades=True,
        )
        assert result is not None
        assert result.confidence >= 0.65
        assert result.relation == AliasRelation.MIGRATED

    def test_small_transfer_low_confidence(self):
        m = TransferMatcher(min_aggregate_usd=100, min_transfer_usd=10, lookback_hours=999999)
        transfers = [
            _make_transfer(amount_usd=200, timestamp=1_000_000),  # old
        ]
        result = m.score_candidate("0xsrc", "0xdst", transfers)
        assert result is not None
        assert result.confidence < 0.40
        assert result.relation == AliasRelation.POSSIBLE

    def test_portfolio_percentage_scoring(self):
        m = TransferMatcher(min_aggregate_usd=100, min_transfer_usd=10, lookback_hours=999999)
        import time
        now = int(time.time())

        # 90% of portfolio transferred
        transfers = [_make_transfer(amount_usd=90_000, timestamp=now - 100)]
        result = m.score_candidate(
            "0xsrc", "0xdst", transfers, source_portfolio_usd=100_000,
        )
        assert result is not None
        assert result.confidence >= 0.25  # high amount significance

    def test_multi_asset_type_bonus(self):
        m = TransferMatcher(min_aggregate_usd=100, min_transfer_usd=10, lookback_hours=999999)
        import time
        now = int(time.time())
        transfers = [
            _make_transfer(amount_usd=5_000, asset_type=AssetType.USDC_E, timestamp=now),
            _make_transfer(amount_usd=3_000, asset_type=AssetType.CONDITIONAL_TOKEN, timestamp=now),
        ]

        # With multi-asset
        result_multi = m.score_candidate("0xsrc", "0xdst", transfers)

        # Single asset
        result_single = m.score_candidate(
            "0xsrc", "0xdst", [transfers[0]],
        )

        assert result_multi is not None
        assert result_single is not None
        # Multi-asset should have higher confidence than single (all else equal)
        assert result_multi.confidence > result_single.confidence


# ---------------------------------------------------------------------------
# MigrationCandidate
# ---------------------------------------------------------------------------


def test_scan_result_to_dict():
    c = MigrationCandidate(
        source_address="0xaaaa",
        destination_address="0xbbbb",
        relation=AliasRelation.MIGRATED,
        confidence=0.85,
        total_transferred_usd=50_000,
        transfer_count=1,
        asset_types=[AssetType.USDC_E],
        first_transfer_ts=1_700_000_000,
        last_transfer_ts=1_700_000_000,
    )
    result = MigrationScanResult(
        leader_address="0xaaaa",
        scan_ts="2024-01-01T00:00:00Z",
        duration_secs=12.345,
        transfers_found=5,
        candidates=[c],
    )
    d = result.to_dict()
    assert d["leader_address"] == "0xaaaa"
    assert d["duration_secs"] == 12.35
    assert d["transfers_found"] == 5
    assert d["candidates_count"] == 1
    assert d["error"] is None
    assert d["candidates"][0]["relation"] == "migrated"


def test_migration_candidate_to_dict():
    c = MigrationCandidate(
        source_address="0xaaaa",
        destination_address="0xbbbb",
        relation=AliasRelation.MIGRATED,
        confidence=0.85,
        total_transferred_usd=100_000,
        transfer_count=3,
        asset_types=[AssetType.USDC_E, AssetType.CONDITIONAL_TOKEN],
        first_transfer_ts=1_700_000_000,
        last_transfer_ts=1_700_100_000,
        is_polymarket_proxy=True,
        destination_has_trades=True,
        hop_depth=1,
    )
    d = c.to_dict()
    assert d["relation"] == "migrated"
    assert d["confidence"] == 0.85
    assert "usdc_e" in d["asset_types"]
    assert "conditional_token" in d["asset_types"]


# ---------------------------------------------------------------------------
# Alias ID
# ---------------------------------------------------------------------------


def test_alias_id_deterministic():
    id1 = _alias_id("0xAAAA", "0xBBBB")
    id2 = _alias_id("0xaaaa", "0xbbbb")
    assert id1 == id2  # case insensitive
    assert id1.startswith("alias-")


def test_alias_id_different_pairs():
    id1 = _alias_id("0xaaaa", "0xbbbb")
    id2 = _alias_id("0xbbbb", "0xaaaa")
    assert id1 != id2  # direction matters


# ---------------------------------------------------------------------------
# Excluded destinations
# ---------------------------------------------------------------------------


def test_known_contracts_excluded():
    from mentat.polymarket.migration_tracker import (
        CTF_EXCHANGE,
        NEGRISK_CTF_EXCHANGE,
        CONDITIONAL_TOKENS,
    )
    assert CTF_EXCHANGE.lower() in _EXCLUDED_DESTINATIONS
    assert NEGRISK_CTF_EXCHANGE.lower() in _EXCLUDED_DESTINATIONS
    assert CONDITIONAL_TOKENS.lower() in _EXCLUDED_DESTINATIONS


# ---------------------------------------------------------------------------
# Venue classification
# ---------------------------------------------------------------------------


def test_classify_bridge():
    for addr in _KNOWN_BRIDGE_CONTRACTS:
        assert classify_destination(addr) == DestinationVenue.BRIDGE


def test_classify_unknown():
    assert classify_destination("0xdeadbeef1234567890abcdef1234567890abcdef") == DestinationVenue.UNKNOWN


def test_classify_case_insensitive():
    bridge_addr = list(_KNOWN_BRIDGE_CONTRACTS.keys())[0]
    assert classify_destination(bridge_addr.upper()) == DestinationVenue.BRIDGE


# ---------------------------------------------------------------------------
# FleetGroup
# ---------------------------------------------------------------------------


def test_fleet_group_to_dict():
    member = MigrationCandidate(
        source_address="0xaaaa",
        destination_address="0xbbbb",
        relation=AliasRelation.FLEET_MEMBER,
        confidence=0.70,
        total_transferred_usd=100_000,
        transfer_count=2,
        asset_types=[AssetType.USDC_E],
        first_transfer_ts=1_700_000_000,
        last_transfer_ts=1_700_100_000,
        destination_venue=DestinationVenue.POLYMARKET,
    )
    fleet = FleetGroup(
        source_address="0xaaaa",
        members=[member],
        total_fleet_value_usd=150_000,
        total_transferred_usd=100_000,
        active_members=1,
    )
    d = fleet.to_dict()
    assert d["member_count"] == 1
    assert d["active_members"] == 1
    assert d["total_fleet_value_usd"] == 150_000
    assert d["members"][0]["destination_venue"] == "polymarket"
    assert d["members"][0]["relation"] == "fleet_member"
