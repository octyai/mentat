"""Indexer for Kalshi trades data with concurrent fetching.

Ported from PMA src/indexers/kalshi/trades.py (MIT license).
Enhanced with configurable data directories and logging.
"""

from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from tqdm import tqdm

from mentat.research.common.indexer import Indexer
from mentat.research.common.storage import RESEARCH_DATA_DIR
from mentat.research.indexers.kalshi.client import KalshiResearchClient

logger = logging.getLogger(__name__)


def _import_duckdb():
    import duckdb
    return duckdb


class KalshiTradesIndexer(Indexer):
    """Fetches and stores Kalshi trades data to parquet files."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        min_ts: int | None = None,
        max_ts: int | None = None,
        max_workers: int = 10,
    ):
        super().__init__(
            name="kalshi_trades",
            description="Backfills Kalshi trades data to parquet files",
        )
        base = Path(data_dir) if data_dir else RESEARCH_DATA_DIR
        self._trades_dir = base / "kalshi" / "trades"
        self._markets_dir = base / "kalshi" / "markets"
        self._cursor_file = base / "kalshi" / ".backfill_trades_cursor"
        self._min_ts = min_ts
        self._max_ts = max_ts
        self._max_workers = max_workers

    def run(self) -> None:
        BATCH_SIZE = 10_000
        duckdb = _import_duckdb()

        self._trades_dir.mkdir(parents=True, exist_ok=True)
        self._cursor_file.parent.mkdir(parents=True, exist_ok=True)

        existing_trade_ids: set[str] = set()
        existing_tickers: set[str] = set()
        parquet_files = list(self._trades_dir.glob("trades_*.parquet"))
        if parquet_files:
            logger.info("Loading existing trades for deduplication...")
            try:
                result = duckdb.sql(
                    f"SELECT DISTINCT trade_id, ticker FROM '{self._trades_dir}/trades_*.parquet'"
                ).fetchall()
                for trade_id, ticker in result:
                    existing_trade_ids.add(trade_id)
                    existing_tickers.add(ticker)
                logger.info("Found %d existing trades", len(existing_trade_ids))
            except Exception:
                pass

        all_tickers_result = duckdb.sql(f"""
            SELECT DISTINCT ticker FROM '{self._markets_dir}/markets_*_*.parquet'
            WHERE volume >= 100
            ORDER BY ticker
        """).fetchall()
        all_tickers = [row[0] for row in all_tickers_result]
        logger.info("Found %d unique markets", len(all_tickers))

        tickers_to_process = [t for t in all_tickers if t not in existing_tickers]
        logger.info(
            "Skipped %d already processed, %d to fetch",
            len(all_tickers) - len(tickers_to_process),
            len(tickers_to_process),
        )

        if not tickers_to_process:
            logger.info("Nothing to process")
            return

        all_trades: list[dict] = []
        total_trades_saved = 0
        next_chunk_idx = 0

        if parquet_files:
            indices = []
            for f in parquet_files:
                parts = f.stem.split("_")
                if len(parts) >= 2:
                    try:
                        indices.append(int(parts[1]))
                    except ValueError:
                        pass
            if indices:
                next_chunk_idx = max(indices) + BATCH_SIZE

        def save_batch(trades_batch: list[dict]) -> int:
            nonlocal next_chunk_idx
            if not trades_batch:
                return 0
            chunk_path = self._trades_dir / f"trades_{next_chunk_idx}_{next_chunk_idx + BATCH_SIZE}.parquet"
            df = pd.DataFrame(trades_batch)
            df.to_parquet(chunk_path)
            next_chunk_idx += BATCH_SIZE
            return len(trades_batch)

        def fetch_ticker_trades(ticker: str) -> list[dict]:
            client = KalshiResearchClient()
            try:
                trades = client.get_market_trades(
                    ticker, min_ts=self._min_ts, max_ts=self._max_ts,
                )
                if not trades:
                    return []
                fetched_at = datetime.now(timezone.utc)
                return [
                    {**asdict(t), "_fetched_at": fetched_at}
                    for t in trades
                    if t.trade_id not in existing_trade_ids
                ]
            finally:
                client.close()

        pbar = tqdm(total=len(tickers_to_process), desc="Fetching trades")
        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            futures = {
                executor.submit(fetch_ticker_trades, ticker): ticker
                for ticker in tickers_to_process
            }

            for future in as_completed(futures):
                ticker = futures[future]
                try:
                    trades_data = future.result()
                    if trades_data:
                        all_trades.extend(trades_data)

                    pbar.update(1)
                    pbar.set_postfix(buffer=len(all_trades), saved=total_trades_saved, last=ticker[-20:])

                    while len(all_trades) >= BATCH_SIZE:
                        saved = save_batch(all_trades[:BATCH_SIZE])
                        total_trades_saved += saved
                        all_trades = all_trades[BATCH_SIZE:]

                except Exception as e:
                    pbar.update(1)
                    logger.warning("Error fetching %s: %s", ticker, e)

        pbar.close()

        if all_trades:
            total_trades_saved += save_batch(all_trades)

        logger.info(
            "Backfill trades complete: %d markets processed, %d trades saved",
            len(tickers_to_process),
            total_trades_saved,
        )
