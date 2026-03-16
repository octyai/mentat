"""Indexer for Polymarket markets data with resumable offset.

Ported from PMA src/indexers/polymarket/markets.py (MIT license).
Enhanced with configurable data directories and logging.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from mentat.research.common.indexer import Indexer
from mentat.research.common.storage import RESEARCH_DATA_DIR
from mentat.research.indexers.polymarket.client import PolymarketResearchClient

logger = logging.getLogger(__name__)

CHUNK_SIZE = 10_000


class PolymarketMarketsIndexer(Indexer):
    """Fetches and stores Polymarket markets data to parquet files."""

    def __init__(self, data_dir: Path | str | None = None):
        super().__init__(
            name="polymarket_markets",
            description="Backfills Polymarket markets data to parquet files",
        )
        base = Path(data_dir) if data_dir else RESEARCH_DATA_DIR
        self._data_dir = base / "polymarket" / "markets"
        self._offset_file = base / "polymarket" / ".backfill_offset"

    def run(self) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._offset_file.parent.mkdir(parents=True, exist_ok=True)

        client = PolymarketResearchClient()

        offset = 0
        if self._offset_file.exists():
            try:
                offset = int(self._offset_file.read_text().strip())
                if offset > 0:
                    logger.info("Resuming from offset: %d", offset)
            except (ValueError, TypeError):
                offset = 0

        all_markets: list[dict] = []
        total = offset

        for markets, next_offset in client.iter_markets(offset=offset):
            if markets:
                fetched_at = datetime.now(timezone.utc)
                for market in markets:
                    record = asdict(market)
                    record["_fetched_at"] = fetched_at
                    all_markets.append(record)

                total += len(markets)
                logger.info("Fetched %d markets (total: %d)", len(markets), total)

                while len(all_markets) >= CHUNK_SIZE:
                    chunk = all_markets[:CHUNK_SIZE]
                    chunk_start = total - len(all_markets)
                    chunk_path = self._data_dir / f"markets_{chunk_start}_{chunk_start + CHUNK_SIZE}.parquet"
                    pd.DataFrame(chunk).to_parquet(chunk_path)
                    all_markets = all_markets[CHUNK_SIZE:]

            if next_offset > 0:
                self._offset_file.write_text(str(next_offset))
            else:
                break

        if all_markets:
            chunk_start = total - len(all_markets)
            chunk_path = self._data_dir / f"markets_{chunk_start}_{chunk_start + len(all_markets)}.parquet"
            pd.DataFrame(all_markets).to_parquet(chunk_path)

        if self._offset_file.exists():
            self._offset_file.unlink()

        client.close()
        logger.info("Backfill complete: %d markets fetched", total)
