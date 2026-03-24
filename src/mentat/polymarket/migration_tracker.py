"""Leader migration tracker: detect when leaders move funds to new accounts.

Monitors on-chain transfers from known leader proxy wallets and traces funds
through intermediaries to identify new Polymarket accounts belonging to the
same trader.  Supports USDC.e (ERC20), native USDC, conditional tokens
(ERC1155), and bridge withdrawals.

Asset types on Polymarket (Polygon mainnet, chain 137):
  - USDC.e (bridged):  0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174  (6 decimals)
  - Native USDC:       0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359  (6 decimals)
  - Conditional tokens: ERC1155 via Gnosis CTF — outcome tokens (Yes/No)
  - POL/MATIC:         native gas token (18 decimals)

Fee-aware matching:
  - Trading fees: variable per market (typically 0-2%), fetched via CLOB /fee-rate
  - Gas fees: negligible on Polygon (~0.001-0.01 USDC equivalent)
  - Bridge fees: variable via fun.xyz proxy, typically 0.1-0.5%
  - Tolerance band for matching: configurable, default 3% to cover worst-case
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Contract addresses (Polygon mainnet)
# ---------------------------------------------------------------------------

USDC_E = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"
NATIVE_USDC = "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359"
POL_TOKEN = "0x0000000000000000000000000000000000001010"

# Polymarket contracts
CTF_EXCHANGE = "0x4bFb41d5B3570DeFd03C39a9A4D8dE6Bd8B8982E"
NEGRISK_CTF_EXCHANGE = "0xC5d563A36AE78145C45a50134d48A1215220f80a"
CONDITIONAL_TOKENS = "0x4D97DCd97eC945f40cF65F87097ACe5EA0476045"

# ERC20 Transfer(address,address,uint256)
ERC20_TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# ERC1155 TransferSingle(address,address,address,uint256,uint256)
ERC1155_TRANSFER_SINGLE_TOPIC = (
    "0xc3d58168c5ae7397731d063d5bbf3d657854427343f4c083240f7aacaa2d0f62"
)
# ERC1155 TransferBatch(address,address,address,uint256[],uint256[])
ERC1155_TRANSFER_BATCH_TOPIC = (
    "0x4a39dc06d4c0dbc64b70af90fd698a233a518aa5d07e595d983b8c0526c8f7fb"
)

# Tracked stablecoins for fund tracing
TRACKED_STABLECOINS = {
    USDC_E.lower(): ("USDC.e", 6),
    NATIVE_USDC.lower(): ("USDC", 6),
}

DEFAULT_RPC = os.getenv("POLYGON_RPC", "")
FALLBACK_RPCS = [
    "https://1rpc.io/matic",
    "https://polygon-bor-rpc.publicnode.com",
    "https://polygon.drpc.org",
]


class AssetType(str, Enum):
    USDC_E = "usdc_e"
    NATIVE_USDC = "native_usdc"
    CONDITIONAL_TOKEN = "conditional_token"
    POL = "pol"
    BRIDGE_WITHDRAWAL = "bridge_withdrawal"
    UNKNOWN = "unknown"


class DestinationVenue(str, Enum):
    POLYMARKET = "polymarket"
    KALSHI = "kalshi"
    BRIDGE = "bridge"           # funds bridged off Polygon — could be cross-venue
    DEX = "dex"                 # DEX swap (Uniswap, 1inch, etc.)
    CEX_DEPOSIT = "cex_deposit"  # centralized exchange deposit address
    UNKNOWN = "unknown"


class AliasRelation(str, Enum):
    MIGRATED = "migrated"          # strong: large single transfer
    SISTER = "sister"              # moderate: recurring partial transfers
    POSSIBLE = "possible"          # weak: circumstantial evidence
    FUNDING_SOURCE = "funding_source"  # reverse: new account funded by old
    FLEET_MEMBER = "fleet_member"  # part of a multi-bot fleet from same source


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class FundTransfer:
    """An on-chain token transfer relevant to migration tracking."""

    tx_hash: str
    block_number: int
    timestamp: int  # unix seconds
    from_address: str
    to_address: str
    asset_type: AssetType
    token_address: str
    amount_raw: int  # raw token units
    amount_usd: float  # normalized to USD
    token_id: int | None = None  # ERC1155 token ID
    fee_amount_usd: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_hash": self.tx_hash,
            "block_number": self.block_number,
            "timestamp": self.timestamp,
            "from_address": self.from_address,
            "to_address": self.to_address,
            "asset_type": self.asset_type.value,
            "token_address": self.token_address,
            "amount_raw": str(self.amount_raw),
            "amount_usd": round(self.amount_usd, 6),
            "token_id": self.token_id,
            "fee_amount_usd": round(self.fee_amount_usd, 6),
        }


@dataclass
class MigrationCandidate:
    """A potential alias / migrated account for an existing leader."""

    source_address: str  # known leader proxy
    destination_address: str  # suspected new account
    relation: AliasRelation
    confidence: float  # 0.0 - 1.0
    total_transferred_usd: float
    transfer_count: int
    asset_types: list[AssetType]
    first_transfer_ts: int
    last_transfer_ts: int
    is_polymarket_proxy: bool | None = None  # None = not yet checked
    destination_has_trades: bool | None = None
    destination_venue: DestinationVenue = DestinationVenue.UNKNOWN
    hop_depth: int = 1  # 1 = direct, 2+ = via intermediary
    intermediaries: list[str] = field(default_factory=list)
    transfers: list[FundTransfer] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_address": self.source_address,
            "destination_address": self.destination_address,
            "relation": self.relation.value,
            "confidence": round(self.confidence, 4),
            "total_transferred_usd": round(self.total_transferred_usd, 2),
            "transfer_count": self.transfer_count,
            "asset_types": [a.value for a in self.asset_types],
            "first_transfer_ts": self.first_transfer_ts,
            "last_transfer_ts": self.last_transfer_ts,
            "is_polymarket_proxy": self.is_polymarket_proxy,
            "destination_has_trades": self.destination_has_trades,
            "destination_venue": self.destination_venue.value,
            "hop_depth": self.hop_depth,
            "intermediaries": self.intermediaries,
        }


@dataclass
class MigrationScanResult:
    """Result of a migration scan for one leader."""

    leader_address: str
    scan_ts: str
    duration_secs: float
    transfers_found: int
    candidates: list[MigrationCandidate]
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "leader_address": self.leader_address,
            "scan_ts": self.scan_ts,
            "duration_secs": round(self.duration_secs, 2),
            "transfers_found": self.transfers_found,
            "candidates": [c.to_dict() for c in self.candidates],
            "candidates_count": len(self.candidates),
            "error": self.error,
        }


@dataclass
class FleetGroup:
    """A group of wallets believed to be operated by the same trader.

    Represents the complete graph: one source leader and all discovered
    downstream accounts (direct transfers, 2-hop, and further fan-out).
    Multiple fleet members running in parallel = a bot fleet.
    """

    source_address: str  # original leader
    members: list[MigrationCandidate]  # all discovered accounts
    total_fleet_value_usd: float = 0.0
    total_transferred_usd: float = 0.0
    active_members: int = 0  # members currently trading

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_address": self.source_address,
            "members": [m.to_dict() for m in self.members],
            "total_fleet_value_usd": round(self.total_fleet_value_usd, 2),
            "total_transferred_usd": round(self.total_transferred_usd, 2),
            "active_members": self.active_members,
            "member_count": len(self.members),
        }


# ---------------------------------------------------------------------------
# On-chain transfer fetcher
# ---------------------------------------------------------------------------


class PolygonTransferTracer:
    """Fetches ERC20 and ERC1155 transfers from Polygon via JSON-RPC.

    Uses raw eth_getLogs — does NOT require web3.py.  Falls back through
    multiple public RPCs if the configured one fails.
    """

    def __init__(self, rpc_url: str | None = None):
        self._rpc_url = rpc_url or DEFAULT_RPC
        self._rpcs = [self._rpc_url] if self._rpc_url else []
        self._rpcs.extend(FALLBACK_RPCS)
        # Remove empty / duplicate entries
        seen: set[str] = set()
        deduped: list[str] = []
        for r in self._rpcs:
            if r and r not in seen:
                deduped.append(r)
                seen.add(r)
        self._rpcs = deduped

    def _rpc_call(self, method: str, params: list[Any]) -> Any:
        """Make a JSON-RPC call, trying each RPC endpoint in order."""
        import httpx

        payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
        last_error = None
        for rpc in self._rpcs:
            try:
                resp = httpx.post(rpc, json=payload, timeout=30.0)
                data = resp.json()
                if "error" in data:
                    last_error = data["error"]
                    continue
                return data.get("result")
            except Exception as e:
                last_error = str(e)
                continue
        raise RuntimeError(f"All RPCs failed. Last error: {last_error}")

    def get_block_number(self) -> int:
        result = self._rpc_call("eth_blockNumber", [])
        return int(result, 16)

    def get_block_timestamp(self, block_number: int) -> int:
        result = self._rpc_call("eth_getBlock", [hex(block_number), False])
        if result and "timestamp" in result:
            return int(result["timestamp"], 16)
        return 0

    def _address_to_topic(self, address: str) -> str:
        """Pad a 20-byte address to a 32-byte log topic."""
        addr = address.lower().replace("0x", "")
        return "0x" + addr.zfill(64)

    def _chunked_get_logs(
        self,
        params: dict[str, Any],
        from_block: int,
        to_block: int,
        chunk_size: int = 9_999,
    ) -> list[dict[str, Any]]:
        """Fetch logs in chunks to respect RPC block range limits."""
        all_logs: list[dict[str, Any]] = []
        current = from_block
        while current <= to_block:
            end = min(current + chunk_size, to_block)
            p = dict(params)
            p["fromBlock"] = hex(current)
            p["toBlock"] = hex(end)
            try:
                logs = self._rpc_call("eth_getLogs", [p])
                if logs:
                    all_logs.extend(logs)
            except Exception as e:
                if "too large" in str(e).lower() or "10000" in str(e):
                    # Bisect the range
                    mid = (current + end) // 2
                    if mid == current:
                        logger.warning("chunk too small at block %d: %s", current, e)
                        current = end + 1
                        continue
                    all_logs.extend(self._chunked_get_logs(params, current, mid, chunk_size // 2))
                    all_logs.extend(self._chunked_get_logs(params, mid + 1, end, chunk_size // 2))
                    current = end + 1
                    continue
                else:
                    logger.warning("getLogs failed blocks %d-%d: %s", current, end, e)
            current = end + 1
        return all_logs

    def get_erc20_transfers_from(
        self,
        from_address: str,
        token_addresses: list[str] | None = None,
        from_block: int | str = "earliest",
        to_block: int | str = "latest",
    ) -> list[FundTransfer]:
        """Fetch ERC20 Transfer events where `from` matches the leader wallet."""
        if token_addresses is None:
            token_addresses = list(TRACKED_STABLECOINS.keys())

        from_topic = self._address_to_topic(from_address)

        # Resolve block numbers for chunking
        if isinstance(from_block, str):
            from_block = 0 if from_block == "earliest" else self.get_block_number()
        if isinstance(to_block, str):
            to_block = self.get_block_number()

        transfers: list[FundTransfer] = []
        for token_addr in token_addresses:
            token_lower = token_addr.lower()
            token_name, decimals = TRACKED_STABLECOINS.get(
                token_lower, ("UNKNOWN", 18)
            )
            asset_type = (
                AssetType.USDC_E if token_lower == USDC_E.lower()
                else AssetType.NATIVE_USDC if token_lower == NATIVE_USDC.lower()
                else AssetType.UNKNOWN
            )

            try:
                logs = self._chunked_get_logs(
                    {"address": token_addr, "topics": [ERC20_TRANSFER_TOPIC, from_topic, None]},
                    from_block, to_block,
                )
            except Exception as e:
                logger.warning(
                    "erc20 transfer fetch failed for %s from %s: %s",
                    token_name, from_address[:10], e,
                )
                continue

            if not logs:
                continue

            for log in logs:
                to_addr = "0x" + log["topics"][2][-40:]
                amount_raw = int(log["data"], 16)
                amount_usd = amount_raw / (10 ** decimals)
                transfers.append(FundTransfer(
                    tx_hash=log["transactionHash"],
                    block_number=int(log["blockNumber"], 16),
                    timestamp=0,  # filled in batch later
                    from_address=from_address.lower(),
                    to_address=to_addr.lower(),
                    asset_type=asset_type,
                    token_address=token_lower,
                    amount_raw=amount_raw,
                    amount_usd=amount_usd,
                ))

        return transfers

    def get_erc1155_transfers_from(
        self,
        from_address: str,
        from_block: int | str = "earliest",
        to_block: int | str = "latest",
    ) -> list[FundTransfer]:
        """Fetch ERC1155 TransferSingle events from the CTF contract."""
        # Resolve block numbers for chunking
        if isinstance(from_block, str):
            from_block = 0 if from_block == "earliest" else self.get_block_number()
        if isinstance(to_block, str):
            to_block = self.get_block_number()

        from_topic = self._address_to_topic(from_address)

        transfers: list[FundTransfer] = []

        for ctf_addr in [CONDITIONAL_TOKENS]:
            try:
                logs = self._chunked_get_logs(
                    {
                        "address": ctf_addr,
                        "topics": [
                            ERC1155_TRANSFER_SINGLE_TOPIC,
                            None,       # operator (indexed)
                            from_topic,  # from (indexed)
                            None,       # to (indexed)
                        ],
                    },
                    from_block, to_block,
                )
            except Exception as e:
                logger.warning(
                    "erc1155 transfer fetch failed from %s: %s",
                    from_address[:10], e,
                )
                continue

            if not logs:
                continue

            for log in logs:
                to_addr = "0x" + log["topics"][3][-40:]
                # data = token_id (uint256) + amount (uint256)
                data = log["data"].replace("0x", "")
                if len(data) >= 128:
                    token_id = int(data[:64], 16)
                    amount_raw = int(data[64:128], 16)
                else:
                    continue

                # Conditional tokens: 1 token = $1 USDC.e at resolution.
                # Pre-resolution value depends on market price, but for migration
                # detection the raw count is sufficient as a USD proxy.
                # We use a 1:1 approximation — conservative for pre-resolution.
                amount_usd = amount_raw / 1e6  # CTF tokens use 6 decimals like USDC.e

                transfers.append(FundTransfer(
                    tx_hash=log["transactionHash"],
                    block_number=int(log["blockNumber"], 16),
                    timestamp=0,
                    from_address=from_address.lower(),
                    to_address=to_addr.lower(),
                    asset_type=AssetType.CONDITIONAL_TOKEN,
                    token_address=ctf_addr.lower(),
                    amount_raw=amount_raw,
                    amount_usd=amount_usd,
                    token_id=token_id,
                ))

        return transfers

    def fill_timestamps(self, transfers: list[FundTransfer]) -> None:
        """Batch-fill block timestamps for transfers. Deduplicates block lookups."""
        blocks = {t.block_number for t in transfers if t.timestamp == 0}
        block_ts: dict[int, int] = {}
        for blk in blocks:
            try:
                ts = self.get_block_timestamp(blk)
                block_ts[blk] = ts
            except Exception:
                block_ts[blk] = 0
        for t in transfers:
            if t.timestamp == 0:
                t.timestamp = block_ts.get(t.block_number, 0)

    def check_has_polymarket_activity(self, address: str) -> bool:
        """Check if an address has interacted with the Polymarket CTF Exchange.

        Looks for OrderFilled events where the address was maker or taker.
        Uses a recent block window to avoid scanning the entire chain.
        """
        from mentat.research.indexers.polymarket.blockchain import ORDER_FILLED_TOPIC

        addr_topic = self._address_to_topic(address)
        try:
            current_block = self.get_block_number()
            # Scan last ~7 days of blocks (~2s/block on Polygon ≈ ~302K blocks)
            from_block = max(0, current_block - 300_000)

            for exchange_addr in [CTF_EXCHANGE, NEGRISK_CTF_EXCHANGE]:
                # Check as maker (indexed topic 2)
                logs = self._rpc_call("eth_getLogs", [{
                    "address": exchange_addr,
                    "topics": [ORDER_FILLED_TOPIC, None, addr_topic],
                    "fromBlock": hex(from_block),
                    "toBlock": "latest",
                }])
                if logs:
                    return True

                # Check as taker (indexed topic 3)
                logs = self._rpc_call("eth_getLogs", [{
                    "address": exchange_addr,
                    "topics": [ORDER_FILLED_TOPIC, None, None, addr_topic],
                    "fromBlock": hex(from_block),
                    "toBlock": "latest",
                }])
                if logs:
                    return True
        except Exception as e:
            logger.warning("polymarket activity check failed for %s: %s", address[:10], e)
        return False


# ---------------------------------------------------------------------------
# Smart matching engine
# ---------------------------------------------------------------------------


class TransferMatcher:
    """Groups and scores transfers to identify migration candidates.

    Smart matching rules:
    - Fee tolerance: transfers won't match exact amounts due to gas + trading
      fees + bridge fees. Default tolerance = 3%.
    - Aggregation: multiple small transfers to the same destination are summed.
    - Minimum significance: ignore dust (< $50 USD).
    - Time windowing: only consider transfers within a configurable lookback.
    - Confidence scoring based on: amount, recency, asset diversity,
      destination activity, transfer pattern.
    """

    def __init__(
        self,
        fee_tolerance_pct: float = 3.0,
        min_transfer_usd: float = 50.0,
        min_aggregate_usd: float = 500.0,
        lookback_hours: float = 168.0,  # 7 days default
    ):
        self.fee_tolerance_pct = fee_tolerance_pct
        self.min_transfer_usd = min_transfer_usd
        self.min_aggregate_usd = min_aggregate_usd
        self.lookback_hours = lookback_hours

    def group_by_destination(
        self, transfers: list[FundTransfer],
    ) -> dict[str, list[FundTransfer]]:
        """Group transfers by destination address, filtering dust."""
        now = int(time.time())
        cutoff = now - int(self.lookback_hours * 3600)

        groups: dict[str, list[FundTransfer]] = {}
        for t in transfers:
            if t.amount_usd < self.min_transfer_usd:
                continue
            if t.timestamp > 0 and t.timestamp < cutoff:
                continue
            # Exclude transfers to known contracts (exchange, CTF, zero address)
            if t.to_address.lower() in _EXCLUDED_DESTINATIONS:
                continue
            groups.setdefault(t.to_address.lower(), []).append(t)

        return groups

    def score_candidate(
        self,
        source_address: str,
        dest_address: str,
        transfers: list[FundTransfer],
        source_portfolio_usd: float | None = None,
        is_polymarket_proxy: bool | None = None,
        has_trades: bool | None = None,
    ) -> MigrationCandidate | None:
        """Score a destination as a migration candidate."""
        total_usd = sum(t.amount_usd for t in transfers)
        if total_usd < self.min_aggregate_usd:
            return None

        asset_types = list({t.asset_type for t in transfers})
        timestamps = [t.timestamp for t in transfers if t.timestamp > 0]
        first_ts = min(timestamps) if timestamps else 0
        last_ts = max(timestamps) if timestamps else 0

        # --- Confidence scoring ---
        confidence = 0.0

        # 1. Amount significance (0-0.30)
        if source_portfolio_usd and source_portfolio_usd > 0:
            pct_of_portfolio = total_usd / source_portfolio_usd
            confidence += min(0.30, pct_of_portfolio * 0.30)
        else:
            # No portfolio context — use absolute thresholds
            if total_usd >= 50_000:
                confidence += 0.25
            elif total_usd >= 10_000:
                confidence += 0.15
            elif total_usd >= 1_000:
                confidence += 0.08

        # 2. Destination is a Polymarket proxy/active trader (0-0.35)
        if is_polymarket_proxy is True:
            confidence += 0.20
        if has_trades is True:
            confidence += 0.15

        # 3. Transfer pattern (0-0.15)
        if len(transfers) == 1 and total_usd >= 10_000:
            # Single large transfer — strong migration signal
            confidence += 0.15
        elif len(transfers) >= 3:
            # Multiple transfers — could be structured to avoid detection
            confidence += 0.10
        elif len(transfers) >= 2:
            confidence += 0.05

        # 4. Asset diversity (0-0.10)
        # Moving both USDC and conditional tokens = higher confidence
        if len(asset_types) >= 2:
            confidence += 0.10
        elif AssetType.USDC_E in asset_types or AssetType.NATIVE_USDC in asset_types:
            confidence += 0.05

        # 5. Recency (0-0.10)
        now = int(time.time())
        hours_ago = (now - last_ts) / 3600 if last_ts > 0 else 999
        if hours_ago < 6:
            confidence += 0.10
        elif hours_ago < 24:
            confidence += 0.07
        elif hours_ago < 72:
            confidence += 0.03

        confidence = min(1.0, confidence)

        # --- Classify relation ---
        if confidence >= 0.65:
            relation = AliasRelation.MIGRATED
        elif confidence >= 0.40:
            relation = AliasRelation.SISTER
        else:
            relation = AliasRelation.POSSIBLE

        return MigrationCandidate(
            source_address=source_address.lower(),
            destination_address=dest_address.lower(),
            relation=relation,
            confidence=confidence,
            total_transferred_usd=total_usd,
            transfer_count=len(transfers),
            asset_types=asset_types,
            first_transfer_ts=first_ts,
            last_transfer_ts=last_ts,
            is_polymarket_proxy=is_polymarket_proxy,
            destination_has_trades=has_trades,
            transfers=transfers,
        )


# Addresses that should not be considered migration targets
_EXCLUDED_DESTINATIONS = {
    CTF_EXCHANGE.lower(),
    NEGRISK_CTF_EXCHANGE.lower(),
    CONDITIONAL_TOKENS.lower(),
    "0x0000000000000000000000000000000000000000",
    "0x000000000000000000000000000000000000dead",
    # Polymarket relayer / exchange proxy addresses
    "0xf988e0c2b35af67f22de83be6e88a4d0f92a37f7",
}

# Known bridge contracts on Polygon — funds leaving to other chains
# These are NOT excluded; they're flagged as potential cross-venue movements
_KNOWN_BRIDGE_CONTRACTS: dict[str, str] = {
    "0x2971adfa57b20e5a416ae5a708a8655a9c74f723": "Polygon PoS Bridge (ERC20)",
    "0xa0c68c638235ee32657e8f720a23cec1bfc6c4de": "Polygon Plasma Bridge",
    "0x5768b3b1a050de3ae3d5dbca49e1455d0ca0a88d": "Across Protocol Bridge",
    "0x9295ee1d8c5b022be115a2ad3c30c72e34e7f096": "Stargate Finance Router",
    "0x1231deb6f5749ef6ce6943a275a1d3e7486f4eae": "LI.FI Diamond Bridge",
    "0xdef171fe48cf0115b1d80b88dc8eab59176fee57": "Paraswap DEX Aggregator",
    "0x1111111254eeb25477b68fb85ed929f73a960582": "1inch Router V5",
    "0x6131b5fae19ea4f9d964eac0408e4408b66337b5": "KyberSwap Router",
}

# Known DEX router contracts on Polygon
_KNOWN_DEX_CONTRACTS: dict[str, str] = {
    "0xe592427a0aece92de3edee1f18e0157c05861564": "Uniswap V3 Router",
    "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45": "Uniswap V3 Router 2",
    "0xa5e0829caced8ffdd4de3c43696c57f7d7a678ff": "QuickSwap Router",
    "0xdef171fe48cf0115b1d80b88dc8eab59176fee57": "Paraswap V5",
}


def classify_destination(address: str) -> DestinationVenue:
    """Classify a destination address by known venue/protocol."""
    addr_lower = address.lower()
    if addr_lower in _KNOWN_BRIDGE_CONTRACTS:
        return DestinationVenue.BRIDGE
    if addr_lower in _KNOWN_DEX_CONTRACTS:
        return DestinationVenue.DEX
    return DestinationVenue.UNKNOWN


# ---------------------------------------------------------------------------
# Migration tracker (orchestrator)
# ---------------------------------------------------------------------------


class MigrationTracker:
    """Orchestrates migration detection for a set of tracked leaders.

    Pipeline:
    1. For each leader, fetch on-chain outbound transfers (ERC20 + ERC1155)
    2. Group by destination, filter dust
    3. Score candidates (amount, pattern, destination activity)
    4. For high-confidence candidates, trace one more level deep
    5. Persist results and emit events
    """

    def __init__(
        self,
        db: MigrationDB | None = None,
        rpc_url: str | None = None,
        max_hop_depth: int = 2,
        fee_tolerance_pct: float = 3.0,
        min_transfer_usd: float = 50.0,
        min_aggregate_usd: float = 500.0,
        lookback_hours: float = 168.0,
        data_api_url: str = "https://data-api.polymarket.com",
    ):
        self._db = db
        self._tracer = PolygonTransferTracer(rpc_url)
        self._matcher = TransferMatcher(
            fee_tolerance_pct=fee_tolerance_pct,
            min_transfer_usd=min_transfer_usd,
            min_aggregate_usd=min_aggregate_usd,
            lookback_hours=lookback_hours,
        )
        self._max_hop_depth = max_hop_depth
        self._data_api_url = data_api_url

    def scan_leader(
        self,
        leader_address: str,
        portfolio_usd: float | None = None,
        from_block: int | None = None,
    ) -> MigrationScanResult:
        """Run a full migration scan for one leader address.

        Args:
            leader_address: The leader's proxy wallet address.
            portfolio_usd: Known portfolio value (for significance scoring).
            from_block: Start block for on-chain scan. If None, scans last ~7 days.
        """
        start = time.monotonic()
        leader = leader_address.lower()
        now_iso = datetime.now(timezone.utc).isoformat()

        try:
            # Determine block range
            if from_block is None:
                current_block = self._tracer.get_block_number()
                # ~7 days on Polygon (~2s blocks = ~302K blocks)
                from_block = max(0, current_block - 300_000)
            else:
                current_block = self._tracer.get_block_number()

            logger.info(
                "migration scan: %s blocks %d→%d",
                leader[:10], from_block, current_block,
            )

            # Phase 1: Fetch outbound transfers
            erc20_transfers = self._tracer.get_erc20_transfers_from(
                leader, from_block=from_block, to_block=current_block,
            )
            erc1155_transfers = self._tracer.get_erc1155_transfers_from(
                leader, from_block=from_block, to_block=current_block,
            )

            all_transfers = erc20_transfers + erc1155_transfers

            # Fill timestamps
            if all_transfers:
                self._tracer.fill_timestamps(all_transfers)

            logger.info(
                "migration scan: %s found %d erc20 + %d erc1155 transfers",
                leader[:10], len(erc20_transfers), len(erc1155_transfers),
            )

            # Phase 2: Group and score
            groups = self._matcher.group_by_destination(all_transfers)
            candidates: list[MigrationCandidate] = []

            for dest, dest_transfers in groups.items():
                # Classify destination: Polymarket, bridge, DEX, or unknown
                venue = classify_destination(dest)

                if venue == DestinationVenue.BRIDGE:
                    # Funds leaving Polygon — potential cross-venue migration
                    # (Kalshi, another Polymarket account on a different chain, etc.)
                    logger.info(
                        "bridge transfer detected: %s → %s ($%.0f, %s)",
                        leader[:10], _KNOWN_BRIDGE_CONTRACTS.get(dest, dest[:10]),
                        sum(t.amount_usd for t in dest_transfers),
                        dest[:10],
                    )

                if venue == DestinationVenue.DEX:
                    # DEX swap — might be converting assets before bridging
                    logger.info(
                        "dex swap detected: %s → %s ($%.0f)",
                        leader[:10], _KNOWN_DEX_CONTRACTS.get(dest, dest[:10]),
                        sum(t.amount_usd for t in dest_transfers),
                    )

                # Skip scoring bridge/DEX contracts as direct candidates
                # (they're intermediaries, not final destinations)
                if venue in (DestinationVenue.BRIDGE, DestinationVenue.DEX):
                    # Still log — bridge outflows are important intelligence
                    continue

                # Check if destination has Polymarket activity
                has_trades = self._check_polymarket_activity_api(dest)
                is_proxy = has_trades  # If it has trades, it's a proxy

                candidate = self._matcher.score_candidate(
                    source_address=leader,
                    dest_address=dest,
                    transfers=dest_transfers,
                    source_portfolio_usd=portfolio_usd,
                    is_polymarket_proxy=is_proxy,
                    has_trades=has_trades,
                )
                if candidate:
                    candidate.destination_venue = (
                        DestinationVenue.POLYMARKET if has_trades
                        else venue
                    )
                    candidates.append(candidate)

            # Phase 3: Deep trace for high-confidence candidates
            if self._max_hop_depth >= 2:
                for candidate in candidates:
                    if candidate.confidence >= 0.30 and not candidate.destination_has_trades:
                        self._trace_hop(candidate, current_block, portfolio_usd)

            # Sort by confidence descending
            candidates.sort(key=lambda c: c.confidence, reverse=True)

            elapsed = time.monotonic() - start

            # Phase 4: Persist
            if self._db is not None:
                for c in candidates:
                    try:
                        self._db.upsert_alias(c)
                    except Exception as e:
                        logger.warning("migration persist failed for %s: %s", c.destination_address[:10], e)

                try:
                    self._db.record_scan(
                        leader_address=leader,
                        duration_secs=elapsed,
                        transfers_found=len(all_transfers),
                        candidates_found=len(candidates),
                    )
                except Exception as e:
                    logger.warning("migration scan log failed: %s", e)

            # Phase 5: Emit events
            for c in candidates:
                if c.confidence >= 0.40:
                    self._emit_migration_event(c)

            return MigrationScanResult(
                leader_address=leader,
                scan_ts=now_iso,
                duration_secs=round(elapsed, 2),
                transfers_found=len(all_transfers),
                candidates=candidates,
            )

        except Exception as e:
            elapsed = time.monotonic() - start
            logger.exception("migration scan failed for %s", leader[:10])
            return MigrationScanResult(
                leader_address=leader,
                scan_ts=now_iso,
                duration_secs=round(elapsed, 2),
                transfers_found=0,
                candidates=[],
                error=str(e),
            )

    def scan_all_leaders(
        self,
        leaders: list[dict[str, Any]],
        max_workers: int = 4,
    ) -> list[MigrationScanResult]:
        """Scan multiple leaders in parallel.

        Args:
            leaders: List of dicts with at least 'address' key, optionally 'portfolio_usd'.
        """
        results: list[MigrationScanResult] = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(
                    self.scan_leader,
                    leader["address"],
                    leader.get("portfolio_usd"),
                ): leader["address"]
                for leader in leaders
            }
            for future in concurrent.futures.as_completed(futures):
                addr = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    logger.info(
                        "migration scan complete: %s → %d candidates (%.1fs)",
                        addr[:10], len(result.candidates), result.duration_secs,
                    )
                except Exception as e:
                    logger.warning("migration scan failed for %s: %s", addr[:10], e)

        return results

    def scan_fleet(
        self,
        leader_address: str,
        portfolio_usd: float | None = None,
        from_block: int | None = None,
        max_depth: int = 3,
    ) -> FleetGroup:
        """Recursively scan a leader and all discovered aliases to build a fleet map.

        Unlike scan_leader() which only looks one level deep, scan_fleet()
        follows the money through multiple hops:
          leader → account A → account B → account C  (depth=3)

        It also detects fan-out patterns where one source splits capital
        across multiple bot accounts running in parallel.

        Args:
            leader_address: The original leader's proxy wallet.
            portfolio_usd: Known portfolio value.
            from_block: Start block for scan. None = last ~7 days.
            max_depth: Maximum recursion depth for tracing.
        """
        leader = leader_address.lower()
        visited: set[str] = {leader}
        all_candidates: list[MigrationCandidate] = []
        queue: list[tuple[str, float | None, int]] = [
            (leader, portfolio_usd, 1)
        ]

        while queue:
            addr, port_usd, depth = queue.pop(0)
            if depth > max_depth:
                continue

            result = self.scan_leader(addr, port_usd, from_block)

            for candidate in result.candidates:
                dest = candidate.destination_address.lower()

                # Tag fleet members when source has multiple active destinations
                active_dests = [
                    c for c in result.candidates
                    if c.destination_has_trades and c.confidence >= 0.30
                ]
                if len(active_dests) > 1:
                    candidate.relation = AliasRelation.FLEET_MEMBER

                all_candidates.append(candidate)

                # Recurse into discovered accounts we haven't visited
                if dest not in visited and candidate.confidence >= 0.30:
                    visited.add(dest)
                    # Get the destination's portfolio value for next scan
                    dest_value = self._get_portfolio_value(dest)
                    queue.append((dest, dest_value, depth + 1))

        # Compute fleet-level stats
        active_count = sum(
            1 for c in all_candidates
            if c.destination_has_trades
        )
        total_transferred = sum(c.total_transferred_usd for c in all_candidates)
        total_value = sum(
            self._get_portfolio_value(c.destination_address) or 0
            for c in all_candidates
        )
        if portfolio_usd:
            total_value += portfolio_usd

        fleet = FleetGroup(
            source_address=leader,
            members=all_candidates,
            total_fleet_value_usd=total_value,
            total_transferred_usd=total_transferred,
            active_members=active_count,
        )

        logger.info(
            "fleet scan complete: %s → %d members (%d active), $%.0f transferred, $%.0f total value",
            leader[:10], len(all_candidates), active_count,
            total_transferred, total_value,
        )

        return fleet

    def _get_portfolio_value(self, address: str) -> float | None:
        """Fetch portfolio value from Polymarket Data API."""
        import httpx
        try:
            resp = httpx.get(
                f"{self._data_api_url}/value",
                params={"user": address.lower()},
                timeout=10.0,
            )
            data = resp.json()
            if isinstance(data, list) and data:
                return float(data[0].get("value", 0))
        except Exception:
            pass
        return None

    def _trace_hop(
        self,
        candidate: MigrationCandidate,
        current_block: int,
        source_portfolio_usd: float | None,
    ) -> None:
        """Trace one more level deep from a candidate's destination."""
        try:
            hop_from = max(0, current_block - 300_000)
            erc20 = self._tracer.get_erc20_transfers_from(
                candidate.destination_address,
                from_block=hop_from,
                to_block=current_block,
            )
            if not erc20:
                return

            self._tracer.fill_timestamps(erc20)
            groups = self._matcher.group_by_destination(erc20)

            for dest, dest_transfers in groups.items():
                total_hop_usd = sum(t.amount_usd for t in dest_transfers)

                # Fee-aware: the amount arriving should be within tolerance
                # of what was sent to the intermediary
                expected_range_low = candidate.total_transferred_usd * (
                    1 - self._matcher.fee_tolerance_pct * 2 / 100
                )
                expected_range_high = candidate.total_transferred_usd * (
                    1 + self._matcher.fee_tolerance_pct / 100
                )

                if total_hop_usd < expected_range_low * 0.2:
                    continue  # Too small relative to original transfer

                has_trades = self._check_polymarket_activity_api(dest)
                if has_trades:
                    # Found a 2-hop migration
                    candidate.hop_depth = 2
                    candidate.intermediaries.append(candidate.destination_address)
                    candidate.destination_address = dest
                    candidate.is_polymarket_proxy = True
                    candidate.destination_has_trades = True
                    candidate.confidence = min(1.0, candidate.confidence + 0.20)
                    if candidate.confidence >= 0.65:
                        candidate.relation = AliasRelation.MIGRATED
                    logger.info(
                        "2-hop migration detected: %s → %s → %s ($%.0f)",
                        candidate.source_address[:10],
                        candidate.intermediaries[-1][:10],
                        dest[:10],
                        total_hop_usd,
                    )
                    return  # First match wins for this candidate

        except Exception as e:
            logger.debug("hop trace failed for %s: %s", candidate.destination_address[:10], e)

    def _check_polymarket_activity_api(self, address: str) -> bool:
        """Check if an address has Polymarket trading activity via Data API."""
        import httpx

        try:
            resp = httpx.get(
                f"{self._data_api_url}/activity",
                params={"user": address.lower(), "limit": 1},
                timeout=10.0,
            )
            data = resp.json()
            return isinstance(data, list) and len(data) > 0
        except Exception:
            return False

    def _emit_migration_event(self, candidate: MigrationCandidate) -> None:
        """Emit a LEADER_MIGRATION event via the event bus."""
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.LEADER_DISCOVERED, {
                    "type": "migration_detected",
                    "source_address": candidate.source_address,
                    "destination_address": candidate.destination_address,
                    "relation": candidate.relation.value,
                    "confidence": candidate.confidence,
                    "total_transferred_usd": candidate.total_transferred_usd,
                    "hop_depth": candidate.hop_depth,
                })
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Database persistence
# ---------------------------------------------------------------------------


class MigrationDB:
    """Database persistence for leader aliases and migration scan audit trail."""

    def __init__(self, backend: Any) -> None:
        from mentat.db.schema import get_schema
        self._backend = backend
        self._backend.execute_script(get_schema("migration_tracker", self._backend.dialect))
        logger.info("migration_tracker db initialized")

    def upsert_alias(self, candidate: MigrationCandidate) -> str:
        """Persist or update a leader alias relationship. Returns alias_id."""
        alias_id = _alias_id(candidate.source_address, candidate.destination_address)

        self._backend.execute(
            """INSERT INTO mentat.leader_aliases
               (alias_id, source_address, destination_address, relation,
                confidence, total_transferred_usd, transfer_count,
                asset_types, first_transfer_ts, last_transfer_ts,
                is_polymarket_proxy, destination_has_trades,
                hop_depth, intermediaries, updated_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (source_address, destination_address) DO UPDATE SET
                   relation = CASE
                       WHEN excluded.confidence > mentat.leader_aliases.confidence
                       THEN excluded.relation
                       ELSE mentat.leader_aliases.relation
                   END,
                   confidence = GREATEST(excluded.confidence, mentat.leader_aliases.confidence),
                   total_transferred_usd = excluded.total_transferred_usd,
                   transfer_count = excluded.transfer_count,
                   asset_types = excluded.asset_types,
                   last_transfer_ts = GREATEST(excluded.last_transfer_ts, mentat.leader_aliases.last_transfer_ts),
                   is_polymarket_proxy = COALESCE(excluded.is_polymarket_proxy, mentat.leader_aliases.is_polymarket_proxy),
                   destination_has_trades = COALESCE(excluded.destination_has_trades, mentat.leader_aliases.destination_has_trades),
                   hop_depth = excluded.hop_depth,
                   intermediaries = excluded.intermediaries,
                   updated_at = excluded.updated_at""",
            (
                alias_id,
                candidate.source_address,
                candidate.destination_address,
                candidate.relation.value,
                candidate.confidence,
                candidate.total_transferred_usd,
                candidate.transfer_count,
                json.dumps([a.value for a in candidate.asset_types]),
                candidate.first_transfer_ts,
                candidate.last_transfer_ts,
                candidate.is_polymarket_proxy,
                candidate.destination_has_trades,
                candidate.hop_depth,
                json.dumps(candidate.intermediaries),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        return alias_id

    def get_aliases(
        self,
        source_address: str | None = None,
        min_confidence: float = 0.0,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Fetch leader aliases, optionally filtered by source and confidence."""
        if source_address:
            return self._backend.fetch_all(
                """SELECT * FROM mentat.leader_aliases
                   WHERE source_address = %s AND confidence >= %s
                   ORDER BY confidence DESC LIMIT %s""",
                (source_address.lower(), min_confidence, limit),
            )
        return self._backend.fetch_all(
            """SELECT * FROM mentat.leader_aliases
               WHERE confidence >= %s
               ORDER BY confidence DESC LIMIT %s""",
            (min_confidence, limit),
        )

    def get_alias_group(self, address: str) -> list[str]:
        """Get all addresses linked to the given address (in either direction)."""
        rows = self._backend.fetch_all(
            """SELECT DISTINCT addr FROM (
                   SELECT destination_address AS addr FROM mentat.leader_aliases
                   WHERE source_address = %s AND confidence >= 0.40
                   UNION
                   SELECT source_address AS addr FROM mentat.leader_aliases
                   WHERE destination_address = %s AND confidence >= 0.40
               ) sub""",
            (address.lower(), address.lower()),
        )
        return [r["addr"] for r in rows]

    def record_scan(
        self,
        leader_address: str,
        duration_secs: float,
        transfers_found: int,
        candidates_found: int,
        error: str | None = None,
    ) -> None:
        """Append a migration scan log entry."""
        self._backend.execute(
            """INSERT INTO timeseries.migration_scan_log
               (scan_id, leader_address, scan_ts, duration_secs,
                transfers_found, candidates_found, error)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (
                f"mscan-{uuid.uuid4().hex[:12]}",
                leader_address.lower(),
                datetime.now(timezone.utc).isoformat(),
                duration_secs,
                transfers_found,
                candidates_found,
                error,
            ),
        )

    def list_scans(
        self, leader_address: str | None = None, limit: int = 20,
    ) -> list[dict[str, Any]]:
        """List recent migration scan log entries."""
        if leader_address:
            return self._backend.fetch_all(
                """SELECT * FROM timeseries.migration_scan_log
                   WHERE leader_address = %s ORDER BY scan_ts DESC LIMIT %s""",
                (leader_address.lower(), limit),
            )
        return self._backend.fetch_all(
            "SELECT * FROM timeseries.migration_scan_log ORDER BY scan_ts DESC LIMIT %s",
            (limit,),
        )

    def record_transfer(self, transfer: FundTransfer) -> None:
        """Persist an individual fund transfer for audit."""
        self._backend.execute(
            """INSERT INTO timeseries.fund_transfer_log
               (transfer_id, tx_hash, block_number, transfer_ts,
                from_address, to_address, asset_type, token_address,
                amount_raw, amount_usd, token_id, fee_amount_usd)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT DO NOTHING""",
            (
                f"xfer-{uuid.uuid4().hex[:12]}",
                transfer.tx_hash,
                transfer.block_number,
                datetime.fromtimestamp(transfer.timestamp, tz=timezone.utc).isoformat()
                if transfer.timestamp > 0
                else datetime.now(timezone.utc).isoformat(),
                transfer.from_address,
                transfer.to_address,
                transfer.asset_type.value,
                transfer.token_address,
                str(transfer.amount_raw),
                transfer.amount_usd,
                transfer.token_id,
                transfer.fee_amount_usd,
            ),
        )


def _alias_id(source: str, dest: str) -> str:
    """Deterministic alias ID from address pair."""
    h = hashlib.sha256(f"{source.lower()}:{dest.lower()}".encode()).hexdigest()[:16]
    return f"alias-{h}"
