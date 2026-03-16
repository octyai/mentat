"""Analyze mispricing percentage by contract price.

Ported from PMA src/analysis/kalshi/mispricing_by_price.py (MIT license).
Enhanced with configurable data directories.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import pandas as pd

from mentat.research.common.analysis import Analysis, AnalysisOutput
from mentat.research.common.chart import ChartConfig, ChartType, UnitType
from mentat.research.common.storage import RESEARCH_DATA_DIR


class MispricingByPriceAnalysis(Analysis):
    """Analyze mispricing by contract price on Kalshi."""

    def __init__(
        self,
        trades_dir: Path | str | None = None,
        markets_dir: Path | str | None = None,
    ):
        super().__init__(
            name="mispricing_by_price",
            description="Mispricing analysis by contract price for takers, makers, and combined",
        )
        self.trades_dir = Path(trades_dir or RESEARCH_DATA_DIR / "kalshi" / "trades")
        self.markets_dir = Path(markets_dir or RESEARCH_DATA_DIR / "kalshi" / "markets")

    def run(self) -> AnalysisOutput:
        con = duckdb.connect()

        df = con.execute(
            f"""
            WITH resolved_markets AS (
                SELECT ticker, result
                FROM '{self.markets_dir}/*.parquet'
                WHERE status = 'finalized'
                  AND result IN ('yes', 'no')
            ),
            taker_positions AS (
                SELECT
                    CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END AS price,
                    CASE WHEN t.taker_side = m.result THEN 1 ELSE 0 END AS won
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
            ),
            maker_positions AS (
                SELECT
                    CASE WHEN t.taker_side = 'yes' THEN t.no_price ELSE t.yes_price END AS price,
                    CASE WHEN t.taker_side != m.result THEN 1 ELSE 0 END AS won
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
            ),
            taker_stats AS (
                SELECT price, COUNT(*) AS total_trades, SUM(won) AS wins,
                    100.0 * SUM(won) / COUNT(*) AS win_rate
                FROM taker_positions GROUP BY price
            ),
            maker_stats AS (
                SELECT price, COUNT(*) AS total_trades, SUM(won) AS wins,
                    100.0 * SUM(won) / COUNT(*) AS win_rate
                FROM maker_positions GROUP BY price
            ),
            combined_positions AS (
                SELECT * FROM taker_positions UNION ALL SELECT * FROM maker_positions
            ),
            combined_stats AS (
                SELECT price, COUNT(*) AS total_trades, SUM(won) AS wins,
                    100.0 * SUM(won) / COUNT(*) AS win_rate
                FROM combined_positions GROUP BY price
            )
            SELECT
                t.price,
                t.win_rate AS taker_win_rate, m.win_rate AS maker_win_rate,
                c.win_rate AS combined_win_rate
            FROM taker_stats t
            JOIN maker_stats m ON t.price = m.price
            JOIN combined_stats c ON t.price = c.price
            WHERE t.price BETWEEN 1 AND 99
            ORDER BY t.price
            """
        ).df()

        df["implied_probability"] = df["price"].astype(float)
        df["taker_mispricing_pct"] = (df["taker_win_rate"] - df["implied_probability"]) / df["implied_probability"] * 100
        df["maker_mispricing_pct"] = (df["maker_win_rate"] - df["implied_probability"]) / df["implied_probability"] * 100
        df["combined_mispricing_pct"] = (df["combined_win_rate"] - df["implied_probability"]) / df["implied_probability"] * 100
        df["taker_mispricing_pp"] = df["taker_win_rate"] - df["implied_probability"]
        df["maker_mispricing_pp"] = df["maker_win_rate"] - df["implied_probability"]
        df["combined_mispricing_pp"] = df["combined_win_rate"] - df["implied_probability"]

        fig = self._create_figure(df)
        chart = self._create_chart(df)

        return AnalysisOutput(figure=fig, data=df, chart=chart)

    def _create_figure(self, df: pd.DataFrame) -> plt.Figure:
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.scatter(df["price"], df["taker_mispricing_pct"], s=30, alpha=0.7, color="#e74c3c", edgecolors="none", label="Taker")
        ax.scatter(df["price"], df["maker_mispricing_pct"], s=30, alpha=0.7, color="#2ecc71", edgecolors="none", label="Maker")
        ax.scatter(df["price"], df["combined_mispricing_pct"], s=30, alpha=0.7, color="#4C72B0", edgecolors="none", label="Combined")
        ax.axhline(y=0, linestyle="--", color="gray", linewidth=1.5, label="Perfect calibration")
        ax.set_xlabel("Contract Price (cents)")
        ax.set_ylabel("Mispricing (%)")
        ax.set_title("Mispricing by Contract Price")
        ax.set_xlim(0, 100)
        ax.set_xticks(range(0, 101, 10))
        ax.legend(loc="lower right")
        plt.tight_layout()
        return fig

    def _create_chart(self, df: pd.DataFrame) -> ChartConfig:
        chart_data = [
            {
                "price": int(row["price"]),
                "Taker": round(row["taker_mispricing_pp"], 2),
                "Maker": round(row["maker_mispricing_pp"], 2),
                "Combined": round(row["combined_mispricing_pp"], 2),
            }
            for _, row in df.iterrows()
        ]

        return ChartConfig(
            type=ChartType.LINE,
            data=chart_data,
            xKey="price",
            yKeys=["Taker", "Maker", "Combined"],
            title="Mispricing by Contract Price",
            yUnit=UnitType.PERCENT,
            xLabel="Contract Price (cents)",
            yLabel="Mispricing (pp)",
            colors={"Taker": "#ef4444", "Maker": "#10b981", "Combined": "#6366f1"},
        )
