"""Analyze Polymarket win rate by price to assess market calibration.

Ported from PMA src/analysis/polymarket/polymarket_win_rate_by_price.py (MIT license).
Enhanced with configurable data directories.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import pandas as pd

from mentat.research.common.analysis import Analysis, AnalysisOutput
from mentat.research.common.chart import ChartConfig, ChartType, UnitType
from mentat.research.common.storage import RESEARCH_DATA_DIR


class PolymarketWinRateByPriceAnalysis(Analysis):
    """Analyze win rate by price to assess market calibration on Polymarket."""

    def __init__(
        self,
        trades_dir: Path | str | None = None,
        legacy_trades_dir: Path | str | None = None,
        markets_dir: Path | str | None = None,
        collateral_lookup_path: Path | str | None = None,
    ):
        super().__init__(
            name="polymarket_win_rate_by_price",
            description="Polymarket win rate vs price market calibration analysis",
        )
        self.trades_dir = Path(trades_dir or RESEARCH_DATA_DIR / "polymarket" / "trades")
        self.legacy_trades_dir = Path(legacy_trades_dir or RESEARCH_DATA_DIR / "polymarket" / "legacy_trades")
        self.markets_dir = Path(markets_dir or RESEARCH_DATA_DIR / "polymarket" / "markets")
        self.collateral_lookup_path = Path(
            collateral_lookup_path or RESEARCH_DATA_DIR / "polymarket" / "fpmm_collateral_lookup.json"
        )

    def run(self) -> AnalysisOutput:
        con = duckdb.connect()

        markets_df = con.execute(
            f"""
            SELECT id, clob_token_ids, outcome_prices, market_maker_address
            FROM '{self.markets_dir}/*.parquet'
            WHERE closed = true
            """
        ).df()

        token_won: dict[str, bool] = {}
        fpmm_resolution: dict[str, int] = {}

        for _, row in markets_df.iterrows():
            try:
                prices = json.loads(row["outcome_prices"]) if row["outcome_prices"] else None
                if not prices or len(prices) != 2:
                    continue
                p0, p1 = float(prices[0]), float(prices[1])

                winning_outcome = None
                if p0 > 0.99 and p1 < 0.01:
                    winning_outcome = 0
                elif p0 < 0.01 and p1 > 0.99:
                    winning_outcome = 1
                else:
                    continue

                token_ids = json.loads(row["clob_token_ids"]) if row["clob_token_ids"] else None
                if token_ids and len(token_ids) == 2:
                    token_won[token_ids[0]] = winning_outcome == 0
                    token_won[token_ids[1]] = winning_outcome == 1

                fpmm_addr = row.get("market_maker_address")
                if isinstance(fpmm_addr, str) and fpmm_addr:
                    fpmm_resolution[fpmm_addr.lower()] = winning_outcome
            except (json.JSONDecodeError, ValueError, TypeError):
                continue

        con.execute("CREATE TABLE token_resolution (token_id VARCHAR, won BOOLEAN)")
        con.executemany("INSERT INTO token_resolution VALUES (?, ?)", list(token_won.items()))

        if self.collateral_lookup_path.exists():
            with open(self.collateral_lookup_path) as f:
                collateral_lookup = json.load(f)
            usdc_markets = {addr.lower() for addr, info in collateral_lookup.items() if info["collateral_symbol"] == "USDC"}
            fpmm_resolution = {k: v for k, v in fpmm_resolution.items() if k in usdc_markets}

        con.execute("CREATE TABLE fpmm_resolution (fpmm_address VARCHAR, winning_outcome BIGINT)")
        if fpmm_resolution:
            con.executemany("INSERT INTO fpmm_resolution VALUES (?, ?)", list(fpmm_resolution.items()))

        ctf_trades_query = f"""
            SELECT
                CASE WHEN t.maker_asset_id = '0' THEN ROUND(100.0 * t.maker_amount / t.taker_amount)
                     ELSE ROUND(100.0 * t.taker_amount / t.maker_amount) END AS price,
                tr.won
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN token_resolution tr ON (
                CASE WHEN t.maker_asset_id = '0' THEN t.taker_asset_id ELSE t.maker_asset_id END = tr.token_id
            )
            WHERE t.taker_amount > 0 AND t.maker_amount > 0

            UNION ALL

            SELECT
                CASE WHEN t.maker_asset_id = '0' THEN ROUND(100.0 - 100.0 * t.maker_amount / t.taker_amount)
                     ELSE ROUND(100.0 - 100.0 * t.taker_amount / t.maker_amount) END AS price,
                NOT tr.won AS won
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN token_resolution tr ON (
                CASE WHEN t.maker_asset_id = '0' THEN t.taker_asset_id ELSE t.maker_asset_id END = tr.token_id
            )
            WHERE t.taker_amount > 0 AND t.maker_amount > 0
        """

        legacy_trades_query = ""
        if fpmm_resolution and self.legacy_trades_dir.exists():
            legacy_trades_query = f"""
                UNION ALL
                SELECT ROUND(100.0 * t.amount::DOUBLE / t.outcome_tokens::DOUBLE) AS price,
                    (t.outcome_index = r.winning_outcome) AS won
                FROM '{self.legacy_trades_dir}/*.parquet' t
                INNER JOIN fpmm_resolution r ON LOWER(t.fpmm_address) = r.fpmm_address
                WHERE t.outcome_tokens::DOUBLE > 0

                UNION ALL
                SELECT ROUND(100.0 - 100.0 * t.amount::DOUBLE / t.outcome_tokens::DOUBLE) AS price,
                    (t.outcome_index != r.winning_outcome) AS won
                FROM '{self.legacy_trades_dir}/*.parquet' t
                INNER JOIN fpmm_resolution r ON LOWER(t.fpmm_address) = r.fpmm_address
                WHERE t.outcome_tokens::DOUBLE > 0
            """

        df = con.execute(
            f"""
            WITH trade_positions AS ({ctf_trades_query} {legacy_trades_query})
            SELECT price, COUNT(*) AS total_trades,
                SUM(CASE WHEN won THEN 1 ELSE 0 END) AS wins,
                100.0 * SUM(CASE WHEN won THEN 1 ELSE 0 END) / COUNT(*) AS win_rate
            FROM trade_positions
            WHERE price >= 1 AND price <= 99
            GROUP BY price ORDER BY price
            """
        ).df()

        metrics = self._compute_calibration_metrics(df)

        fig = self._create_figure(df, metrics)
        chart = self._create_chart(df)

        return AnalysisOutput(figure=fig, data=df, chart=chart, metadata=metrics)

    def _compute_calibration_metrics(self, df: pd.DataFrame) -> dict:
        total_trades = df["total_trades"].sum()
        epsilon = 1e-6

        brier_sum = 0.0
        ece_sum = 0.0
        log_loss_sum = 0.0

        for _, row in df.iterrows():
            p = row["price"] / 100.0
            wins = row["wins"]
            losses = row["total_trades"] - wins
            brier_sum += wins * (p - 1) ** 2 + losses * p ** 2
            ece_sum += row["total_trades"] * abs(row["win_rate"] / 100.0 - p)
            p_clamped = max(min(p, 1 - epsilon), epsilon)
            log_loss_sum += wins * (-math.log(p_clamped)) + losses * (-math.log(1 - p_clamped))

        return {
            "brier_score": round(brier_sum / total_trades, 4) if total_trades > 0 else 0.0,
            "log_loss": round(log_loss_sum / total_trades, 4) if total_trades > 0 else 0.0,
            "ece": round(ece_sum / total_trades, 4) if total_trades > 0 else 0.0,
            "total_trades": int(total_trades),
        }

    def _create_figure(self, df: pd.DataFrame, metrics: dict | None = None) -> plt.Figure:
        fig, ax = plt.subplots(figsize=(10, 10))
        ax.scatter(df["price"], df["win_rate"], s=30, alpha=0.8, color="#4C72B0", edgecolors="none")
        ax.plot([0, 100], [0, 100], linestyle="--", color="#D65F5F", linewidth=1.5, label="Perfect calibration")
        ax.set_xlabel("Contract Price (cents)")
        ax.set_ylabel("Win Rate (%)")
        ax.set_title("Polymarket: Win Rate vs Price (Market Calibration)")
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        ax.set_aspect("equal")
        ax.legend(loc="upper left")

        if metrics:
            metrics_text = (
                f"Brier Score: {metrics['brier_score']:.4f}\n"
                f"Log Loss: {metrics['log_loss']:.4f}\n"
                f"ECE: {metrics['ece']:.4f}\n"
                f"Trades: {metrics['total_trades']:,}"
            )
            ax.text(0.98, 0.02, metrics_text, transform=ax.transAxes, fontsize=10,
                    verticalalignment="bottom", horizontalalignment="right",
                    bbox={"boxstyle": "round", "facecolor": "white", "alpha": 0.8})

        plt.tight_layout()
        return fig

    def _create_chart(self, df: pd.DataFrame) -> ChartConfig:
        chart_data = [
            {"price": int(row["price"]), "actual": round(row["win_rate"], 2), "implied": int(row["price"])}
            for _, row in df.iterrows()
            if 1 <= row["price"] <= 99
        ]

        return ChartConfig(
            type=ChartType.LINE,
            data=chart_data,
            xKey="price",
            yKeys=["actual", "implied"],
            title="Polymarket: Actual Win Rate vs Contract Price",
            strokeDasharrays=[None, "5 5"],
            yUnit=UnitType.PERCENT,
            xLabel="Contract Price (cents)",
            yLabel="Actual Win Rate (%)",
        )
