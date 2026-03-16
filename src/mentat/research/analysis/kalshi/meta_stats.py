"""Generate meta statistics for the Kalshi dataset.

Ported from PMA src/analysis/kalshi/meta_stats.py (MIT license).
Enhanced with configurable data directories.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from mentat.research.common.analysis import Analysis, AnalysisOutput
from mentat.research.common.storage import RESEARCH_DATA_DIR


class MetaStatsAnalysis(Analysis):
    """Generate meta statistics for the Kalshi dataset."""

    def __init__(
        self,
        trades_dir: Path | str | None = None,
        markets_dir: Path | str | None = None,
    ):
        super().__init__(
            name="meta_stats",
            description="Dataset meta statistics including trade and market counts",
        )
        self.trades_dir = Path(trades_dir or RESEARCH_DATA_DIR / "kalshi" / "trades")
        self.markets_dir = Path(markets_dir or RESEARCH_DATA_DIR / "kalshi" / "markets")

    def run(self) -> AnalysisOutput:
        con = duckdb.connect()

        trade_stats = con.execute(
            f"""
            SELECT
                COUNT(*) AS num_trades,
                SUM(count) AS total_volume,
                COUNT(DISTINCT ticker) AS num_tickers
            FROM '{self.trades_dir}/*.parquet'
            """
        ).fetchone()

        num_trades = trade_stats[0]
        total_volume = trade_stats[1]
        num_tickers_from_trades = trade_stats[2]

        market_stats = con.execute(
            f"""
            SELECT
                COUNT(*) AS num_markets,
                COUNT(DISTINCT event_ticker) AS num_events
            FROM '{self.markets_dir}/*.parquet'
            """
        ).fetchone()

        num_markets = market_stats[0]
        num_events = market_stats[1]

        df = pd.DataFrame([
            {"metric": "num_trades", "value": num_trades, "formatted": f"{num_trades:,}"},
            {"metric": "num_trades_millions", "value": num_trades / 1e6, "formatted": f"{num_trades / 1e6:.1f}"},
            {"metric": "total_volume", "value": total_volume, "formatted": f"{int(total_volume):,}"},
            {"metric": "total_volume_billions", "value": total_volume / 1e9, "formatted": f"{total_volume / 1e9:.2f}"},
            {"metric": "num_markets", "value": num_markets, "formatted": f"{num_markets:,}"},
            {"metric": "num_events", "value": num_events, "formatted": f"{num_events:,}"},
            {"metric": "num_tickers_from_trades", "value": num_tickers_from_trades, "formatted": f"{num_tickers_from_trades:,}"},
        ])

        return AnalysisOutput(figure=None, data=df, chart=None)
