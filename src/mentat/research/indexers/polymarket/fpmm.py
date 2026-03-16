"""Fixed Product Market Maker (FPMM) trades indexer for legacy Polymarket AMM.

Decodes FPMMBuy and FPMMSell events from per-market FPMM contracts deployed
on Polygon, and backfills trades to partitioned parquet files.

Requires optional dependency: pip install mentat[research-blockchain]
"""

from __future__ import annotations

import concurrent.futures
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mentat.research.common.indexer import Indexer
from mentat.research.common.storage import RESEARCH_DATA_DIR
from mentat.research.indexers.polymarket.models import FPMMTrade

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Event signatures (keccak256 of the canonical ABI signature string)
# ---------------------------------------------------------------------------

FPMM_BUY_TOPIC = "0x4f62afead84fd88cbb6afe5ce1f3395feb3b54e3af5cee8862407a3b67b77562"
FPMM_SELL_TOPIC = "0x249b1b8330dfe06b5dbce5174b0e62c4d5e9c52b4e54d6a7b9b5c8e8c6548ea7"

# ---------------------------------------------------------------------------
# ABI definitions for the two FPMM events
# ---------------------------------------------------------------------------

FPMM_BUY_ABI: dict[str, Any] = {
    "anonymous": False,
    "inputs": [
        {"indexed": True, "name": "buyer", "type": "address"},
        {"indexed": False, "name": "investmentAmount", "type": "uint256"},
        {"indexed": False, "name": "feeAmount", "type": "uint256"},
        {"indexed": True, "name": "outcomeIndex", "type": "uint256"},
        {"indexed": False, "name": "outcomeTokensBought", "type": "uint256"},
    ],
    "name": "FPMMBuy",
    "type": "event",
}

FPMM_SELL_ABI: dict[str, Any] = {
    "anonymous": False,
    "inputs": [
        {"indexed": True, "name": "seller", "type": "address"},
        {"indexed": False, "name": "returnAmount", "type": "uint256"},
        {"indexed": False, "name": "feeAmount", "type": "uint256"},
        {"indexed": True, "name": "outcomeIndex", "type": "uint256"},
        {"indexed": False, "name": "outcomeTokensSold", "type": "uint256"},
    ],
    "name": "FPMMSell",
    "type": "event",
}

# Default deployment block for the earliest known FPMM contracts on Polygon.
# Individual callers may pass a more targeted from_block to narrow the scan.
FPMM_DEFAULT_START_BLOCK = int(os.getenv("FPMM_START_BLOCK", "15000000"))

POLYGON_RPC = os.getenv("POLYGON_RPC", "")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _decode_fpmm_log(
    log: dict[str, Any],
    buy_contract: Any,
    sell_contract: Any,
) -> FPMMTrade | None:
    """Decode a single FPMM log entry into an FPMMTrade.

    Args:
        log: Raw log dict returned by ``eth.get_logs``.
        buy_contract: web3 contract instance carrying the FPMMBuy ABI.
        sell_contract: web3 contract instance carrying the FPMMSell ABI.

    Returns:
        A decoded ``FPMMTrade``, or ``None`` if the topic is unrecognised.
    """
    topic0 = log["topics"][0].hex() if hasattr(log["topics"][0], "hex") else log["topics"][0]
    fpmm_address = log["address"]

    if topic0 == FPMM_BUY_TOPIC:
        decoded = buy_contract.events.FPMMBuy().process_log(log)
        args = decoded["args"]
        return FPMMTrade(
            block_number=log["blockNumber"],
            transaction_hash=log["transactionHash"].hex(),
            log_index=log["logIndex"],
            fpmm_address=fpmm_address,
            trader=args["buyer"],
            amount=args["investmentAmount"],
            fee_amount=args["feeAmount"],
            outcome_index=args["outcomeIndex"],
            outcome_tokens=args["outcomeTokensBought"],
            is_buy=True,
        )

    if topic0 == FPMM_SELL_TOPIC:
        decoded = sell_contract.events.FPMMSell().process_log(log)
        args = decoded["args"]
        return FPMMTrade(
            block_number=log["blockNumber"],
            transaction_hash=log["transactionHash"].hex(),
            log_index=log["logIndex"],
            fpmm_address=fpmm_address,
            trader=args["seller"],
            amount=args["returnAmount"],
            fee_amount=args["feeAmount"],
            outcome_index=args["outcomeIndex"],
            outcome_tokens=args["outcomeTokensSold"],
            is_buy=False,
        )

    return None


# ---------------------------------------------------------------------------
# Indexer
# ---------------------------------------------------------------------------


class FPMMTradesIndexer(Indexer):
    """Backfills legacy Polymarket FPMM trades from Polygon blockchain.

    Fetches ``FPMMBuy`` and ``FPMMSell`` events from one or more FPMM
    contract addresses, decodes them into ``FPMMTrade`` records, and
    persists partitioned parquet files in ``{data_dir}/polymarket/fpmm_trades/``.

    Backfill progress is checkpointed to a cursor file so interrupted runs
    can be resumed without re-fetching already processed blocks.

    Args:
        data_dir: Root data directory. Defaults to ``RESEARCH_DATA_DIR``.
        from_block: First block to index. Defaults to cursor file value or
            ``FPMM_DEFAULT_START_BLOCK`` when no cursor exists.
        to_block: Last block to index (inclusive). Defaults to the chain tip
            at the time ``run()`` is called.
        fpmm_addresses: Explicit list of FPMM contract addresses to scan.
            Each address is checksummed before use. When ``None`` the caller
            is expected to provide addresses via subclass or environment.
        chunk_size: Number of blocks to fetch per RPC call.
        max_workers: Thread-pool concurrency for parallel chunk fetching.
        rpc_url: Polygon JSON-RPC endpoint. Falls back to ``POLYGON_RPC``
            environment variable.
    """

    _BATCH_SIZE: int = 10_000

    def __init__(
        self,
        data_dir: Path | str | None = None,
        from_block: int | None = None,
        to_block: int | None = None,
        fpmm_addresses: list[str] | None = None,
        chunk_size: int = 1000,
        max_workers: int = 5,
        rpc_url: str | None = None,
    ) -> None:
        super().__init__(
            name="polymarket_fpmm_trades",
            description="Backfills legacy Polymarket FPMM trades from Polygon blockchain",
        )
        base = Path(data_dir) if data_dir else RESEARCH_DATA_DIR
        self._trades_dir = base / "polymarket" / "fpmm_trades"
        self._cursor_file = base / "polymarket" / ".fpmm_backfill_cursor"
        self._from_block = from_block
        self._to_block = to_block
        self._fpmm_addresses: list[str] | None = fpmm_addresses
        self._chunk_size = chunk_size
        self._max_workers = max_workers
        self._rpc_url = rpc_url or POLYGON_RPC

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_web3_client(self) -> Any:
        """Instantiate and return a configured Web3 instance for Polygon."""
        from mentat.research.indexers.polymarket.blockchain import _import_web3
        Web3, ExtraDataToPOAMiddleware = _import_web3()

        if not self._rpc_url:
            raise ValueError(
                "Polygon RPC URL required. Set POLYGON_RPC environment variable "
                "or pass rpc_url to FPMMTradesIndexer."
            )

        w3 = Web3(Web3.HTTPProvider(self._rpc_url, request_kwargs={"timeout": 30}))
        w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
        return w3

    def _make_event_contracts(self, w3: Any, address: str) -> tuple[Any, Any]:
        """Return (buy_contract, sell_contract) bound to *address*.

        Both contracts are built from a minimal ABI containing only the
        relevant event so that ``process_log`` can decode the data fields.
        """
        from mentat.research.indexers.polymarket.blockchain import _import_web3
        Web3, _ = _import_web3()
        checksum = Web3.to_checksum_address(address)
        buy_contract = w3.eth.contract(address=checksum, abi=[FPMM_BUY_ABI])
        sell_contract = w3.eth.contract(address=checksum, abi=[FPMM_SELL_ABI])
        return buy_contract, sell_contract

    def _get_next_chunk_idx(self) -> int:
        """Return the next available chunk index based on existing parquet files."""
        existing = list(self._trades_dir.glob("fpmm_trades_*.parquet"))
        if not existing:
            return 0
        indices: list[int] = []
        for f in existing:
            parts = f.stem.split("_")
            # filename pattern: fpmm_trades_{start}_{end}.parquet → parts[2]
            if len(parts) >= 3:
                try:
                    indices.append(int(parts[2]))
                except ValueError:
                    pass
        return max(indices) + self._BATCH_SIZE if indices else 0

    def _save_batch(self, records: list[dict[str, Any]]) -> None:
        """Persist a list of trade dicts to a new parquet chunk file."""
        import pandas as pd

        if not records:
            return
        chunk_idx = self._get_next_chunk_idx()
        chunk_path = (
            self._trades_dir
            / f"fpmm_trades_{chunk_idx}_{chunk_idx + self._BATCH_SIZE}.parquet"
        )
        df = pd.DataFrame(records)
        df.to_parquet(chunk_path)
        logger.debug("Saved %d trades to %s", len(records), chunk_path)

    def _fetch_logs_for_chunk(
        self,
        w3: Any,
        from_block: int,
        to_block: int,
        addresses: list[str],
    ) -> list[dict[str, Any]]:
        """Fetch all FPMM event logs for a single block range.

        Automatically halves the range and retries when the RPC node rejects
        the request as too large (mirrors the pattern in ``blockchain.py``).

        Args:
            w3: Configured Web3 instance.
            from_block: Inclusive start block.
            to_block: Inclusive end block.
            addresses: Checksummed FPMM contract addresses to filter.

        Returns:
            Raw log dicts for the requested range.
        """
        try:
            filter_params: dict[str, Any] = {
                "topics": [[FPMM_BUY_TOPIC, FPMM_SELL_TOPIC]],
                "fromBlock": from_block,
                "toBlock": to_block,
            }
            if addresses:
                filter_params["address"] = addresses
            return list(w3.eth.get_logs(filter_params))
        except Exception as exc:
            if "too large" in str(exc).lower() and from_block < to_block:
                mid = (from_block + to_block) // 2
                left = self._fetch_logs_for_chunk(w3, from_block, mid, addresses)
                right = self._fetch_logs_for_chunk(w3, mid + 1, to_block, addresses)
                return left + right
            logger.warning(
                "Error fetching logs for blocks %d-%d: %s", from_block, to_block, exc
            )
            return []

    def _decode_logs(
        self,
        logs: list[dict[str, Any]],
        contract_cache: dict[str, tuple[Any, Any]],
        w3: Any,
    ) -> list[FPMMTrade]:
        """Decode raw logs into ``FPMMTrade`` objects.

        Args:
            logs: Raw log dicts.
            contract_cache: Mutable dict mapping ``fpmm_address → (buy, sell)``
                contract pairs; populated lazily during this call.
            w3: Web3 instance used to create new contract pairs on demand.

        Returns:
            Successfully decoded trades.
        """
        trades: list[FPMMTrade] = []
        for log in logs:
            address = log["address"]
            if address not in contract_cache:
                contract_cache[address] = self._make_event_contracts(w3, address)
            buy_c, sell_c = contract_cache[address]
            try:
                trade = _decode_fpmm_log(log, buy_c, sell_c)
                if trade is not None:
                    trades.append(trade)
            except Exception as exc:
                logger.warning(
                    "Failed to decode log tx=%s idx=%s: %s",
                    log.get("transactionHash", "?"),
                    log.get("logIndex", "?"),
                    exc,
                )
        return trades

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Execute the FPMM backfill.

        Fetches buy/sell events in block-range chunks, decodes them into
        ``FPMMTrade`` records, buffers them into ``_BATCH_SIZE`` batches,
        and flushes each batch to a parquet file.  The cursor file is
        updated after every chunk so the run is safely resumable.
        """
        self._trades_dir.mkdir(parents=True, exist_ok=True)
        self._cursor_file.parent.mkdir(parents=True, exist_ok=True)

        w3 = self._build_web3_client()

        # Determine block range
        from_block = self._from_block
        if from_block is None:
            if self._cursor_file.exists():
                try:
                    from_block = int(self._cursor_file.read_text().strip())
                    logger.info("Resuming FPMM backfill from block %d", from_block)
                except (ValueError, TypeError):
                    from_block = FPMM_DEFAULT_START_BLOCK
            else:
                from_block = FPMM_DEFAULT_START_BLOCK

        to_block = self._to_block if self._to_block is not None else w3.eth.block_number

        logger.info(
            "Starting FPMM backfill: blocks %d → %d, addresses=%s",
            from_block,
            to_block,
            len(self._fpmm_addresses) if self._fpmm_addresses else "all",
        )

        # Checksum-encode addresses once
        from mentat.research.indexers.polymarket.blockchain import _import_web3
        Web3, _ = _import_web3()
        addresses: list[str] = []
        if self._fpmm_addresses:
            addresses = [Web3.to_checksum_address(a) for a in self._fpmm_addresses]

        # Build block-range chunks
        ranges: list[tuple[int, int]] = []
        current = from_block
        while current <= to_block:
            end = min(current + self._chunk_size - 1, to_block)
            ranges.append((current, end))
            current = end + 1

        # Per-address contract cache (populated lazily)
        contract_cache: dict[str, tuple[Any, Any]] = {}

        all_records: list[dict[str, Any]] = []
        total_saved = 0

        from tqdm import tqdm
        pbar = tqdm(total=len(ranges), desc="FPMM backfill", unit=" chunks")

        def _process_chunk(
            start: int, end: int
        ) -> tuple[list[dict[str, Any]], int, int]:
            from dataclasses import asdict as _asdict
            fetched_at = datetime.now(timezone.utc)
            logs = self._fetch_logs_for_chunk(w3, start, end, addresses)
            trades = self._decode_logs(logs, contract_cache, w3)
            records: list[dict[str, Any]] = []
            for trade in trades:
                row = _asdict(trade)
                row["_fetched_at"] = fetched_at
                records.append(row)
            return records, start, end

        try:
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=self._max_workers
            ) as executor:
                for batch_start in range(0, len(ranges), self._max_workers):
                    batch = ranges[batch_start : batch_start + self._max_workers]
                    futures = {
                        executor.submit(_process_chunk, start, end): (start, end)
                        for start, end in batch
                    }

                    # Collect results in submission order so the cursor always
                    # advances monotonically
                    ordered: dict[tuple[int, int], list[dict[str, Any]]] = {}
                    for future in concurrent.futures.as_completed(futures):
                        records, start, end = future.result()
                        ordered[(start, end)] = records

                    last_end = from_block
                    for start, end in batch:
                        chunk_records = ordered[(start, end)]
                        all_records.extend(chunk_records)

                        while len(all_records) >= self._BATCH_SIZE:
                            self._save_batch(all_records[: self._BATCH_SIZE])
                            total_saved += self._BATCH_SIZE
                            all_records = all_records[self._BATCH_SIZE :]

                        last_end = end
                        pbar.update(1)
                        pbar.set_postfix(
                            block=end, buffer=len(all_records), saved=total_saved
                        )

                    # Checkpoint after each parallel batch
                    self._cursor_file.write_text(str(last_end))

        except KeyboardInterrupt:
            logger.info("FPMM backfill interrupted. Progress saved to cursor.")
        finally:
            pbar.close()

        # Flush any remaining records
        if all_records:
            self._save_batch(all_records)
            total_saved += len(all_records)

        # Remove cursor on clean completion
        if self._cursor_file.exists():
            self._cursor_file.unlink()

        logger.info("FPMM backfill complete: %d trades saved", total_saved)
