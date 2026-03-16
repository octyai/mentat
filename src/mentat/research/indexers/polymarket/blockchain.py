"""Polygon blockchain trade indexer for Polymarket on-chain data.

Ported from PMA src/indexers/polymarket/blockchain.py (MIT license).
Requires optional dependency: pip install mentat[research-blockchain]
"""

from __future__ import annotations

import concurrent.futures
import logging
import os
from collections.abc import Generator
from typing import Any

from mentat.research.indexers.polymarket.models import BlockchainTrade

logger = logging.getLogger(__name__)

# Contract addresses
CTF_EXCHANGE = "0x4bFb41d5B3570DeFd03C39a9A4D8dE6Bd8B8982E"
NEGRISK_CTF_EXCHANGE = "0xC5d563A36AE78145C45a50134d48A1215220f80a"

# OrderFilled event signature
ORDER_FILLED_TOPIC = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"

ORDER_FILLED_ABI = {
    "anonymous": False,
    "inputs": [
        {"indexed": True, "name": "orderHash", "type": "bytes32"},
        {"indexed": True, "name": "maker", "type": "address"},
        {"indexed": True, "name": "taker", "type": "address"},
        {"indexed": False, "name": "makerAssetId", "type": "uint256"},
        {"indexed": False, "name": "takerAssetId", "type": "uint256"},
        {"indexed": False, "name": "makerAmountFilled", "type": "uint256"},
        {"indexed": False, "name": "takerAmountFilled", "type": "uint256"},
        {"indexed": False, "name": "fee", "type": "uint256"},
    ],
    "name": "OrderFilled",
    "type": "event",
}

POLYGON_RPC = os.getenv("POLYGON_RPC", "")

# Polymarket CTF Exchange deployment block
POLYMARKET_START_BLOCK = int(os.getenv("POLYMARKET_START_BLOCK", "33605403"))


def _import_web3():
    try:
        from web3 import Web3
        from web3.middleware import ExtraDataToPOAMiddleware
        return Web3, ExtraDataToPOAMiddleware
    except ImportError:
        raise ImportError(
            "web3 is required for blockchain indexing. "
            "Install with: pip install mentat[research-blockchain]"
        )


class PolygonClient:
    """Client for fetching Polymarket trades from Polygon blockchain."""

    def __init__(self, rpc_url: str | None = None):
        Web3, ExtraDataToPOAMiddleware = _import_web3()

        self.rpc_url = rpc_url or POLYGON_RPC
        if not self.rpc_url:
            raise ValueError(
                "Polygon RPC URL required. Set POLYGON_RPC environment variable "
                "or pass rpc_url parameter."
            )

        self.w3 = Web3(Web3.HTTPProvider(self.rpc_url, request_kwargs={"timeout": 30}))
        self.w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)

        self.ctf_exchange = self.w3.eth.contract(
            address=Web3.to_checksum_address(CTF_EXCHANGE), abi=[ORDER_FILLED_ABI],
        )
        self.negrisk_exchange = self.w3.eth.contract(
            address=Web3.to_checksum_address(NEGRISK_CTF_EXCHANGE), abi=[ORDER_FILLED_ABI],
        )

    def get_block_number(self) -> int:
        return self.w3.eth.block_number

    def get_block_timestamp(self, block_number: int) -> int:
        block = self.w3.eth.get_block(block_number)
        return block["timestamp"]

    def _decode_order_filled(self, log: dict[str, Any], contract: Any) -> BlockchainTrade:
        decoded = contract.events.OrderFilled().process_log(log)
        args = decoded["args"]
        return BlockchainTrade(
            block_number=log["blockNumber"],
            transaction_hash=log["transactionHash"].hex(),
            log_index=log["logIndex"],
            order_hash=args["orderHash"].hex(),
            maker=args["maker"],
            taker=args["taker"],
            maker_asset_id=args["makerAssetId"],
            taker_asset_id=args["takerAssetId"],
            maker_amount=args["makerAmountFilled"],
            taker_amount=args["takerAmountFilled"],
            fee=args["fee"],
        )

    def get_trades(
        self,
        from_block: int,
        to_block: int,
        contract_address: str = CTF_EXCHANGE,
    ) -> list[BlockchainTrade]:
        Web3, _ = _import_web3()
        contract = (
            self.ctf_exchange
            if contract_address.lower() == CTF_EXCHANGE.lower()
            else self.negrisk_exchange
        )

        logs = self.w3.eth.get_logs({
            "address": Web3.to_checksum_address(contract_address),
            "topics": [ORDER_FILLED_TOPIC],
            "fromBlock": from_block,
            "toBlock": to_block,
        })

        trades = []
        for log in logs:
            try:
                trade = self._decode_order_filled(log, contract)
                trades.append(trade)
            except Exception as e:
                logger.warning("Error decoding log: %s", e)

        return trades

    def _fetch_chunk(
        self, start: int, end: int, contract_address: str,
    ) -> tuple[list[BlockchainTrade], int, int]:
        try:
            trades = self.get_trades(start, end, contract_address)
            return trades, start, end
        except Exception as e:
            if "too large" in str(e).lower():
                mid = (start + end) // 2
                t1, _, _ = self._fetch_chunk(start, mid, contract_address)
                t2, _, _ = self._fetch_chunk(mid + 1, end, contract_address)
                return t1 + t2, start, end
            else:
                logger.warning("Error fetching blocks %d-%d: %s", start, end, e)
                return [], start, end

    def iter_trades(
        self,
        from_block: int,
        to_block: int | None = None,
        chunk_size: int = 1000,
        contract_address: str = CTF_EXCHANGE,
        max_workers: int = 5,
    ) -> Generator[tuple[list[BlockchainTrade], int, int], None, None]:
        if to_block is None:
            to_block = self.get_block_number()

        ranges = []
        current = from_block
        while current <= to_block:
            end = min(current + chunk_size - 1, to_block)
            ranges.append((current, end))
            current = end + 1

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            for batch_start in range(0, len(ranges), max_workers):
                batch = ranges[batch_start : batch_start + max_workers]
                futures = {
                    executor.submit(self._fetch_chunk, start, end, contract_address): (start, end)
                    for start, end in batch
                }

                results = {}
                for future in concurrent.futures.as_completed(futures):
                    trades, start, end = future.result()
                    results[(start, end)] = trades

                for start, end in batch:
                    yield results[(start, end)], start, end
