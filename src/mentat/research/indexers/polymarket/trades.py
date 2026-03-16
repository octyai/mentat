"""Indexer for Polymarket trades from the Polygon blockchain.

Ported from PMA src/indexers/polymarket/trades.py (MIT license).
Enhanced with configurable data directories and logging.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from tqdm import tqdm

from mentat.research.common.indexer import Indexer
from mentat.research.common.storage import RESEARCH_DATA_DIR
from mentat.research.indexers.polymarket.blockchain import (
    CTF_EXCHANGE,
    NEGRISK_CTF_EXCHANGE,
    POLYMARKET_START_BLOCK,
    PolygonClient,
)

logger = logging.getLogger(__name__)


class PolymarketTradesIndexer(Indexer):
    """Fetches and stores Polymarket trades from the Polygon blockchain."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        from_block: int | None = None,
        to_block: int | None = None,
        chunk_size: int = 1000,
    ):
        super().__init__(
            name="polymarket_trades",
            description="Backfills Polymarket trades from Polygon blockchain to parquet files",
        )
        base = Path(data_dir) if data_dir else RESEARCH_DATA_DIR
        self._trades_dir = base / "polymarket" / "trades"
        self._cursor_file = base / "polymarket" / ".backfill_block_cursor"
        self._from_block = from_block
        self._to_block = to_block
        self._chunk_size = chunk_size

    def run(self) -> None:
        BATCH_SIZE = 10_000
        self._trades_dir.mkdir(parents=True, exist_ok=True)
        self._cursor_file.parent.mkdir(parents=True, exist_ok=True)

        client = PolygonClient()
        current_block = client.get_block_number()

        from_block = self._from_block
        if from_block is None:
            if self._cursor_file.exists():
                try:
                    from_block = int(self._cursor_file.read_text().strip())
                    logger.info("Resuming from block %d", from_block)
                except (ValueError, TypeError):
                    from_block = POLYMARKET_START_BLOCK
            else:
                from_block = POLYMARKET_START_BLOCK

        to_block = self._to_block if self._to_block is not None else current_block

        logger.info("Fetching trades from block %d to %d", from_block, to_block)

        all_trades: list[dict] = []
        total_saved = 0
        contracts = [
            ("CTF Exchange", CTF_EXCHANGE),
            ("NegRisk CTF Exchange", NEGRISK_CTF_EXCHANGE),
        ]

        def get_next_chunk_idx() -> int:
            existing = list(self._trades_dir.glob("trades_*.parquet"))
            if not existing:
                return 0
            indices = []
            for f in existing:
                parts = f.stem.split("_")
                if len(parts) >= 2:
                    try:
                        indices.append(int(parts[1]))
                    except ValueError:
                        pass
            return max(indices) + BATCH_SIZE if indices else 0

        def save_batch(trades_batch: list[dict]) -> None:
            nonlocal total_saved
            if not trades_batch:
                return
            chunk_idx = get_next_chunk_idx()
            chunk_path = self._trades_dir / f"trades_{chunk_idx}_{chunk_idx + BATCH_SIZE}.parquet"
            df = pd.DataFrame(trades_batch)
            df.to_parquet(chunk_path)
            total_saved += len(trades_batch)

        ranges = []
        current = from_block
        while current <= to_block:
            end = min(current + self._chunk_size - 1, to_block)
            ranges.append((current, end))
            current = end + 1

        pbar = tqdm(total=len(ranges), desc="Backfilling", unit=" chunks")

        try:
            for chunk_start, chunk_end in ranges:
                fetched_at = datetime.now(timezone.utc)

                for contract_name, contract_address in contracts:
                    trades = client.get_trades(
                        from_block=chunk_start,
                        to_block=chunk_end,
                        contract_address=contract_address,
                    )
                    for trade in trades:
                        trade_dict = asdict(trade)
                        trade_dict["maker_asset_id"] = str(trade_dict["maker_asset_id"])
                        trade_dict["taker_asset_id"] = str(trade_dict["taker_asset_id"])
                        trade_dict["_fetched_at"] = fetched_at
                        trade_dict["_contract"] = contract_name
                        all_trades.append(trade_dict)

                pbar.update(1)
                pbar.set_postfix(block=chunk_end, buffer=len(all_trades), saved=total_saved)

                while len(all_trades) >= BATCH_SIZE:
                    save_batch(all_trades[:BATCH_SIZE])
                    all_trades = all_trades[BATCH_SIZE:]

                self._cursor_file.write_text(str(chunk_end))

        except KeyboardInterrupt:
            logger.info("Interrupted. Progress saved.")
        finally:
            pbar.close()

        if all_trades:
            save_batch(all_trades)

        if self._cursor_file.exists():
            self._cursor_file.unlink()

        logger.info("Backfill complete: %d trades saved", total_saved)
