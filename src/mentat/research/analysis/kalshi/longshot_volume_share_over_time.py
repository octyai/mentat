"""Analyze longshot volume share evolution over time.

Ported from PMA src/analysis/kalshi/longshot_volume_share_over_time.py (MIT license).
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


class LongshotVolumeShareOverTimeAnalysis(Analysis):
    """Analyze longshot volume share over time on Kalshi."""

    def __init__(
        self,
        trades_dir: Path | str | None = None,
        markets_dir: Path | str | None = None,
    ):
        super().__init__(
            name="longshot_volume_share_over_time",
            description="Taker volume share in longshot contracts (1-20c) by quarter",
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
            taker_trades AS (
                SELECT
                    DATE_TRUNC('quarter', t.created_time) AS quarter,
                    CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END AS price,
                    t.count AS contracts,
                    t.count * (CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END) / 100.0 AS volume_usd
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
            ),
            bucketed AS (
                SELECT quarter,
                    CASE
                        WHEN price BETWEEN 1 AND 10 THEN '1-10c'
                        WHEN price BETWEEN 11 AND 20 THEN '11-20c'
                        WHEN price BETWEEN 21 AND 30 THEN '21-30c'
                        WHEN price BETWEEN 31 AND 40 THEN '31-40c'
                        WHEN price BETWEEN 41 AND 50 THEN '41-50c'
                        WHEN price BETWEEN 51 AND 60 THEN '51-60c'
                        WHEN price BETWEEN 61 AND 70 THEN '61-70c'
                        WHEN price BETWEEN 71 AND 80 THEN '71-80c'
                        WHEN price BETWEEN 81 AND 90 THEN '81-90c'
                        WHEN price BETWEEN 91 AND 99 THEN '91-99c'
                    END AS price_bucket,
                    CASE WHEN price BETWEEN 1 AND 20 THEN 1 ELSE 0 END AS is_longshot,
                    volume_usd, contracts
                FROM taker_trades
            )
            SELECT quarter, price_bucket, is_longshot,
                SUM(volume_usd) AS volume_usd, SUM(contracts) AS contracts, COUNT(*) AS n_trades
            FROM bucketed
            GROUP BY quarter, price_bucket, is_longshot
            ORDER BY quarter, price_bucket
            """
        ).df()

        df["quarter"] = pd.to_datetime(df["quarter"])
        quarterly_totals = df.groupby("quarter")["volume_usd"].sum().reset_index()
        quarterly_totals.columns = ["quarter", "total_volume"]

        df = df.merge(quarterly_totals, on="quarter")
        df["volume_share"] = df["volume_usd"] / df["total_volume"] * 100

        longshot_df = (
            df[df["is_longshot"] == 1]
            .groupby("quarter")
            .agg({"volume_usd": "sum", "contracts": "sum", "n_trades": "sum"})
            .reset_index()
        )
        longshot_df = longshot_df.merge(quarterly_totals, on="quarter")
        longshot_df["longshot_share"] = longshot_df["volume_usd"] / longshot_df["total_volume"] * 100

        fig = self._create_figure(longshot_df)
        chart = self._create_chart(longshot_df, df, quarterly_totals)

        return AnalysisOutput(figure=fig, data=longshot_df, chart=chart)

    def _create_figure(self, longshot_df: pd.DataFrame) -> plt.Figure:
        fig, ax = plt.subplots(figsize=(12, 6))
        quarters = longshot_df["quarter"].values
        x = np.arange(len(quarters))
        quarter_labels = [f"{pd.Timestamp(q).year} Q{(pd.Timestamp(q).month - 1) // 3 + 1}" for q in quarters]

        ax.plot(x, longshot_df["longshot_share"], color="#9b59b6", linewidth=2, marker="o", markersize=6)
        ax.fill_between(x, longshot_df["longshot_share"], alpha=0.3, color="#9b59b6")
        ax.set_xlabel("Quarter")
        ax.set_ylabel("Longshot Volume Share (%)")
        ax.set_title("Taker Volume Share in Longshot Contracts (1-20c)")
        ax.set_xticks(x)
        ax.set_xticklabels(quarter_labels, rotation=45, ha="right")
        ax.set_ylim(0, max(longshot_df["longshot_share"]) * 1.1)
        plt.tight_layout()
        return fig

    def _create_chart(
        self, longshot_df: pd.DataFrame, df: pd.DataFrame, quarterly_totals: pd.DataFrame,
    ) -> ChartConfig:
        pivot_df = df.pivot_table(index="quarter", columns="price_bucket", values="volume_share", aggfunc="sum").fillna(0)
        bucket_order = ["1-10c", "11-20c", "21-30c", "31-40c", "41-50c", "51-60c", "61-70c", "71-80c", "81-90c", "91-99c"]
        pivot_df = pivot_df[[c for c in bucket_order if c in pivot_df.columns]]

        valid_quarters = set(pd.to_datetime(quarterly_totals[quarterly_totals["total_volume"] >= 1e6]["quarter"]))
        pivot_filtered = pivot_df[pivot_df.index.isin(valid_quarters)]

        bucket_keys = ["1_10", "11_20", "21_30", "31_40", "41_50", "51_60", "61_70", "71_80", "81_90", "91_99"]
        bucket_key_map = dict(zip(bucket_order, bucket_keys))

        chart_data = [
            {
                "quarter": f"{pd.Timestamp(q).year} Q{(pd.Timestamp(q).month - 1) // 3 + 1}",
                **{bucket_key_map[b]: round(pivot_filtered.loc[q, b], 2) if b in pivot_filtered.columns else 0 for b in bucket_order},
            }
            for q in pivot_filtered.index
        ]

        return ChartConfig(
            type=ChartType.STACKED_BAR_100,
            data=chart_data,
            xKey="quarter",
            yKeys=bucket_keys,
            title="Taker Volume Distribution by Price",
            yUnit=UnitType.PERCENT,
            xLabel="Quarter",
            yLabel="Volume Share (%)",
        )
