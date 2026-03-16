"""Indexer for Kalshi markets data with resumable cursor.

Ported from PMA src/indexers/kalshi/markets.py (MIT license).
Enhanced with configurable data directories and logging.
"""

from __future__ import annotations

import logging
from pathlib import Path

from mentat.research.common.indexer import Indexer
from mentat.research.common.storage import RESEARCH_DATA_DIR, ParquetStorage
from mentat.research.indexers.kalshi.client import KalshiResearchClient

logger = logging.getLogger(__name__)


class KalshiMarketsIndexer(Indexer):
    """Fetches and stores Kalshi markets data to parquet files."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        min_close_ts: int | None = None,
        max_close_ts: int | None = None,
    ):
        super().__init__(
            name="kalshi_markets",
            description="Backfills Kalshi markets data to parquet files",
        )
        base = Path(data_dir) if data_dir else RESEARCH_DATA_DIR
        self._data_dir = base / "kalshi" / "markets"
        self._cursor_file = base / "kalshi" / ".backfill_cursor"
        self._min_close_ts = min_close_ts
        self._max_close_ts = max_close_ts

    def run(self) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._cursor_file.parent.mkdir(parents=True, exist_ok=True)

        client = KalshiResearchClient()
        storage = ParquetStorage(data_dir=self._data_dir)

        cursor = None
        if self._cursor_file.exists():
            cursor = self._cursor_file.read_text().strip() or None
            if cursor:
                logger.info("Resuming from cursor: %s...", cursor[:20])

        total = 0
        for markets, next_cursor in client.iter_markets(
            limit=1000,
            cursor=cursor,
            min_close_ts=self._min_close_ts,
            max_close_ts=self._max_close_ts,
        ):
            if markets:
                total_stored = storage.append_markets(markets)
                total += len(markets)
                logger.info("Fetched %d markets (total: %d, stored: %d)", len(markets), total, total_stored)

            if next_cursor:
                self._cursor_file.write_text(next_cursor)
            else:
                if self._cursor_file.exists():
                    self._cursor_file.unlink()
                break

        client.close()
        logger.info("Backfill complete: %d markets fetched", total)
