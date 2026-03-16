"""Compare expected value of YES vs NO bets at each price level.

Ported from PMA src/analysis/kalshi/ev_yes_vs_no.py (MIT license).
Enhanced with configurable data directories.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from mentat.research.common.analysis import Analysis, AnalysisOutput
from mentat.research.common.chart import ChartConfig, ChartType, UnitType
from mentat.research.common.storage import RESEARCH_DATA_DIR


class EvYesVsNoAnalysis(Analysis):
    """Analyze expected value of YES vs NO bets by price on Kalshi."""

    def __init__(
        self,
        trades_dir: Path | str | None = None,
        markets_dir: Path | str | None = None,
    ):
        super().__init__(
            name="ev_yes_vs_no",
            description="Expected value comparison of YES vs NO bets by price level",
        )
        self.trades_dir = Path(trades_dir or RESEARCH_DATA_DIR / "kalshi" / "trades")
        self.markets_dir = Path(markets_dir or RESEARCH_DATA_DIR / "kalshi" / "markets")

    def run(self) -> AnalysisOutput:
        con = duckdb.connect()

        yes_df = con.execute(
            f"""
            SELECT
                t.yes_price AS price,
                SUM(CASE WHEN m.result = 'yes' THEN t.count ELSE 0 END) * 1.0 / SUM(t.count) AS win_rate,
                SUM(t.count) AS total_contracts
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN '{self.markets_dir}/*.parquet' m ON t.ticker = m.ticker
            WHERE m.result IN ('yes', 'no')
              AND t.yes_price BETWEEN 1 AND 99
            GROUP BY t.yes_price
            ORDER BY t.yes_price
            """
        ).df()

        no_df = con.execute(
            f"""
            SELECT
                t.no_price AS price,
                SUM(CASE WHEN m.result = 'no' THEN t.count ELSE 0 END) * 1.0 / SUM(t.count) AS win_rate,
                SUM(t.count) AS total_contracts
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN '{self.markets_dir}/*.parquet' m ON t.ticker = m.ticker
            WHERE m.result IN ('yes', 'no')
              AND t.no_price BETWEEN 1 AND 99
            GROUP BY t.no_price
            ORDER BY t.no_price
            """
        ).df()

        yes_df["ev"] = 100 * yes_df["win_rate"] - yes_df["price"]
        no_df["ev"] = 100 * no_df["win_rate"] - no_df["price"]

        combined_df = pd.DataFrame({"price": range(1, 100)})
        combined_df = combined_df.merge(
            yes_df[["price", "ev", "total_contracts"]].rename(
                columns={"ev": "yes_ev", "total_contracts": "yes_contracts"}
            ),
            on="price", how="left",
        )
        combined_df = combined_df.merge(
            no_df[["price", "ev", "total_contracts"]].rename(
                columns={"ev": "no_ev", "total_contracts": "no_contracts"}
            ),
            on="price", how="left",
        )
        combined_df["best_ev"] = np.maximum(
            combined_df["yes_ev"].fillna(-100), combined_df["no_ev"].fillna(-100),
        )
        combined_df["best_bet"] = np.where(
            combined_df["yes_ev"].fillna(-100) > combined_df["no_ev"].fillna(-100), "YES", "NO",
        )

        fig = self._create_figure(yes_df, no_df)
        chart = self._create_chart(yes_df, no_df)

        return AnalysisOutput(figure=fig, data=combined_df, chart=chart)

    def _create_figure(self, yes_df: pd.DataFrame, no_df: pd.DataFrame) -> plt.Figure:
        fig, ax = plt.subplots(figsize=(12, 7))
        ax.plot(yes_df["price"], yes_df["ev"], label="YES bets", color="#2ecc71", linewidth=2.5)
        ax.plot(no_df["price"], no_df["ev"], label="NO bets", color="#e74c3c", linewidth=2.5)
        ax.fill_between(yes_df["price"], yes_df["ev"], 0, alpha=0.3, color="#2ecc71")
        ax.fill_between(no_df["price"], no_df["ev"], 0, alpha=0.3, color="#e74c3c")
        ax.axhline(y=0, color="black", linestyle="-", alpha=0.7, linewidth=1)
        ax.axvline(x=50, color="gray", linestyle="--", alpha=0.5)
        ax.set_xlabel("Purchase Price (cents)")
        ax.set_ylabel("Expected Value (cents per contract)")
        ax.set_title("Expected Value of YES vs NO Bets by Price Level")
        ax.set_xlim(1, 99)
        ax.legend(loc="upper left")
        ax.grid(True, alpha=0.3)
        plt.tight_layout()
        return fig

    def _create_chart(self, yes_df: pd.DataFrame, no_df: pd.DataFrame) -> ChartConfig:
        chart_data = []
        for price in range(1, 100):
            yes_row = yes_df[yes_df["price"] == price]
            no_row = no_df[no_df["price"] == price]
            entry: dict = {"price": price}
            entry["yes_ev"] = round(float(yes_row["ev"].values[0]), 2) if len(yes_row) > 0 else 0
            entry["no_ev"] = round(float(no_row["ev"].values[0]), 2) if len(no_row) > 0 else 0
            chart_data.append(entry)

        return ChartConfig(
            type=ChartType.LINE,
            data=chart_data,
            xKey="price",
            yKeys=["yes_ev", "no_ev"],
            title="Expected Value: YES vs NO Bets by Price",
            yUnit=UnitType.CENTS,
            xLabel="Purchase Price (cents)",
            yLabel="Expected Value (cents per contract)",
            colors={"yes_ev": "#2ecc71", "no_ev": "#e74c3c"},
        )
