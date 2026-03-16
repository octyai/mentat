"""Comprehensive statistical tests for market microstructure claims.

Ported from PMA src/analysis/kalshi/statistical_tests.py (MIT license).
Enhanced with configurable data directories.

Tests:
1. Trade size: makers > takers (consistency across price levels)
2. YES/NO asymmetry: NO outperforms YES (significance at each price)
3. Category variation: gaps are statistically different
4. Trade size -> performance: regression with proper SEs
5. Maker direction: NO > YES (significance)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import mannwhitneyu, pearsonr, spearmanr, ttest_ind

from mentat.research.analysis.kalshi.util.categories import CATEGORY_SQL, get_group
from mentat.research.common.analysis import Analysis, AnalysisOutput
from mentat.research.common.storage import RESEARCH_DATA_DIR


class StatisticalTestsAnalysis(Analysis):
    """Run comprehensive statistical tests for market efficiency claims."""

    def __init__(
        self,
        trades_dir: Path | str | None = None,
        markets_dir: Path | str | None = None,
    ):
        super().__init__(
            name="statistical_tests",
            description="Comprehensive statistical tests for market efficiency claims",
        )
        self.trades_dir = Path(trades_dir or RESEARCH_DATA_DIR / "kalshi" / "trades")
        self.markets_dir = Path(markets_dir or RESEARCH_DATA_DIR / "kalshi" / "markets")

    def run(self) -> AnalysisOutput:
        con = duckdb.connect()
        results: dict[str, Any] = {}

        price_bin_df = self._test_trade_size_by_role(con)
        n_maker_larger = price_bin_df["maker_larger"].sum()
        n_significant = (price_bin_df["p_value"] < 0.05).sum()
        results["trade_size_consistency"] = {
            "bins_maker_larger": int(n_maker_larger),
            "bins_total": len(price_bin_df),
            "bins_significant_p05": int(n_significant),
            "overall_ratio": float(price_bin_df["ratio"].mean()),
        }

        asymmetry_df = self._test_yes_no_asymmetry(con)
        results["yes_no_asymmetry"] = {
            "prices_no_better": int(asymmetry_df["no_better"].sum()),
            "prices_total": len(asymmetry_df),
            "prices_significant": int((asymmetry_df["p_value"] < 0.05).sum()),
            "avg_ev_diff": float(asymmetry_df["ev_diff"].mean()),
        }

        pairwise_df = self._test_category_gaps(con)
        results["category_comparisons"] = {
            "all_significant_vs_finance": int((pairwise_df["p_value"] < 0.05).sum()),
            "total_comparisons": len(pairwise_df),
            "max_cohens_d": float(pairwise_df["cohens_d"].abs().max()) if len(pairwise_df) > 0 else 0.0,
        }

        regression_results = self._test_trade_size_performance(con)
        results["trade_size_regression"] = regression_results

        direction_df = self._test_maker_direction(con)
        results["maker_direction"] = {
            "ranges_no_better": int(direction_df["no_better"].sum()),
            "ranges_total": len(direction_df),
            "ranges_significant": int((direction_df["p_value"] < 0.05).sum()),
        }

        summary_rows = []
        for test_name, test_results in results.items():
            for metric, value in test_results.items():
                summary_rows.append({"test": test_name, "metric": metric, "value": value})

        return AnalysisOutput(figure=None, data=pd.DataFrame(summary_rows), chart=None)

    def _test_trade_size_by_role(self, con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
        trade_size_by_price = con.execute(
            f"""
            WITH resolved_markets AS (
                SELECT ticker FROM '{self.markets_dir}/*.parquet'
                WHERE status = 'finalized' AND result IN ('yes', 'no')
            )
            SELECT
                CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END AS price,
                t.count * (CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END) / 100.0 AS taker_size,
                t.count * (CASE WHEN t.taker_side = 'yes' THEN t.no_price ELSE t.yes_price END) / 100.0 AS maker_size
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN resolved_markets m ON t.ticker = m.ticker
            """
        ).df()

        trade_size_by_price["price_bin"] = pd.cut(trade_size_by_price["price"], bins=10, labels=False) + 1

        results_list = []
        for price_bin in range(1, 11):
            subset = trade_size_by_price[trade_size_by_price["price_bin"] == price_bin]
            if len(subset) < 100:
                continue

            taker_sizes = subset["taker_size"].values
            maker_sizes = subset["maker_size"].values
            u_stat, p_value = mannwhitneyu(maker_sizes, taker_sizes, alternative="greater")
            n1, n2 = len(maker_sizes), len(taker_sizes)
            r_effect = 1 - (2 * u_stat) / (n1 * n2)

            results_list.append({
                "price_bin": f"{(price_bin - 1) * 10 + 1}-{price_bin * 10}c",
                "taker_mean": float(np.mean(taker_sizes)),
                "maker_mean": float(np.mean(maker_sizes)),
                "ratio": float(np.mean(maker_sizes) / np.mean(taker_sizes)),
                "p_value": float(p_value),
                "effect_size_r": float(r_effect),
                "n_trades": len(subset),
                "maker_larger": bool(np.mean(maker_sizes) > np.mean(taker_sizes)),
            })

        return pd.DataFrame(results_list)

    def _test_yes_no_asymmetry(self, con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
        yes_no_by_price = con.execute(
            f"""
            WITH resolved_markets AS (
                SELECT ticker, result FROM '{self.markets_dir}/*.parquet'
                WHERE status = 'finalized' AND result IN ('yes', 'no')
            ),
            yes_trades AS (
                SELECT t.yes_price AS price,
                       CASE WHEN m.result = 'yes' THEN 1.0 ELSE 0.0 END AS won,
                       t.count AS contracts
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
                WHERE t.taker_side = 'yes'
            ),
            no_trades AS (
                SELECT t.no_price AS price,
                       CASE WHEN m.result = 'no' THEN 1.0 ELSE 0.0 END AS won,
                       t.count AS contracts
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
                WHERE t.taker_side = 'no'
            )
            SELECT 'YES' AS side, price, won, contracts FROM yes_trades
            UNION ALL
            SELECT 'NO' AS side, price, won, contracts FROM no_trades
            """
        ).df()

        test_prices = [1, 2, 3, 5, 10, 15, 20, 25, 50, 75, 80, 85, 90, 95, 97, 99]
        results_list = []

        for price in test_prices:
            yes_data = yes_no_by_price[(yes_no_by_price["side"] == "YES") & (yes_no_by_price["price"] == price)]
            no_data = yes_no_by_price[(yes_no_by_price["side"] == "NO") & (yes_no_by_price["price"] == price)]

            if len(yes_data) < 100 or len(no_data) < 100:
                continue

            yes_win_rate = (yes_data["won"] * yes_data["contracts"]).sum() / yes_data["contracts"].sum()
            no_win_rate = (no_data["won"] * no_data["contracts"]).sum() / no_data["contracts"].sum()

            yes_n = yes_data["contracts"].sum()
            no_n = no_data["contracts"].sum()
            yes_wins = (yes_data["won"] * yes_data["contracts"]).sum()
            no_wins = (no_data["won"] * no_data["contracts"]).sum()

            p_pooled = (yes_wins + no_wins) / (yes_n + no_n)
            se = np.sqrt(p_pooled * (1 - p_pooled) * (1 / yes_n + 1 / no_n))
            z_stat = (no_win_rate - yes_win_rate) / se if se > 0 else 0
            p_value = 2 * (1 - stats.norm.cdf(abs(z_stat)))

            yes_ev = (yes_win_rate * 100 - price) / price * 100
            no_ev = (no_win_rate * 100 - price) / price * 100

            results_list.append({
                "price": price,
                "yes_win_rate": float(yes_win_rate),
                "no_win_rate": float(no_win_rate),
                "yes_ev": float(yes_ev),
                "no_ev": float(no_ev),
                "ev_diff": float(no_ev - yes_ev),
                "z_statistic": float(z_stat),
                "p_value": float(p_value),
                "no_better": bool(no_win_rate > yes_win_rate),
            })

        return pd.DataFrame(results_list)

    def _test_category_gaps(self, con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
        category_trades = con.execute(
            f"""
            WITH resolved_markets AS (
                SELECT ticker, event_ticker, result FROM '{self.markets_dir}/*.parquet'
                WHERE status = 'finalized' AND result IN ('yes', 'no')
            )
            SELECT
                {CATEGORY_SQL.replace("event_ticker", "m.event_ticker")} AS category,
                CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END AS taker_price,
                CASE WHEN t.taker_side = m.result THEN 1.0 ELSE 0.0 END AS taker_won,
                t.count AS contracts
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN resolved_markets m ON t.ticker = m.ticker
            """
        ).df()

        category_trades["group"] = category_trades["category"].apply(get_group)
        category_trades["taker_excess"] = category_trades["taker_won"] - category_trades["taker_price"] / 100

        finance_data = category_trades[category_trades["group"] == "Finance"]["taker_excess"].values
        pairwise_results = []

        for group in category_trades["group"].unique():
            if group == "Finance":
                continue
            other_data = category_trades[category_trades["group"] == group]["taker_excess"].values
            if len(other_data) < 100 or len(finance_data) < 100:
                continue

            t_stat, p_value = ttest_ind(finance_data, other_data, equal_var=False)
            d = self._cohens_d(finance_data, other_data)
            pairwise_results.append({
                "comparison": f"Finance vs {group}",
                "finance_mean": float(np.mean(finance_data) * 100),
                "other_mean": float(np.mean(other_data) * 100),
                "diff_pp": float((np.mean(finance_data) - np.mean(other_data)) * 100),
                "t_statistic": float(t_stat),
                "p_value": float(p_value),
                "cohens_d": float(d),
            })

        df = pd.DataFrame(pairwise_results)
        return df.sort_values("diff_pp", ascending=False) if len(df) > 0 else df

    def _test_trade_size_performance(self, con: duckdb.DuckDBPyConnection) -> dict[str, float]:
        trade_perf = con.execute(
            f"""
            WITH resolved_markets AS (
                SELECT ticker, result FROM '{self.markets_dir}/*.parquet'
                WHERE status = 'finalized' AND result IN ('yes', 'no')
            )
            SELECT
                t.count * (CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END) / 100.0 AS trade_size,
                CASE WHEN t.taker_side = 'yes' THEN t.yes_price ELSE t.no_price END AS price,
                CASE WHEN t.taker_side = m.result THEN 1.0 ELSE 0.0 END AS won
            FROM '{self.trades_dir}/*.parquet' t
            INNER JOIN resolved_markets m ON t.ticker = m.ticker
            """
        ).df()

        trade_perf["excess"] = trade_perf["won"] - trade_perf["price"] / 100
        trade_perf["log_size"] = np.log10(trade_perf["trade_size"].clip(lower=0.01))

        sample = trade_perf.sample(n=min(1_000_000, len(trade_perf)), random_state=42)
        pearson_r, pearson_p = pearsonr(sample["log_size"], sample["excess"])
        spearman_r, spearman_p = spearmanr(sample["log_size"], sample["excess"])

        return {
            "pearson_r": float(pearson_r),
            "pearson_p": float(pearson_p),
            "spearman_r": float(spearman_r),
            "spearman_p": float(spearman_p),
        }

    def _test_maker_direction(self, con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
        maker_direction = con.execute(
            f"""
            WITH resolved_markets AS (
                SELECT ticker, result FROM '{self.markets_dir}/*.parquet'
                WHERE status = 'finalized' AND result IN ('yes', 'no')
            ),
            maker_yes AS (
                SELECT t.yes_price AS price,
                       CASE WHEN m.result = 'yes' THEN 1.0 ELSE 0.0 END AS won,
                       t.count AS contracts
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
                WHERE t.taker_side = 'no'
            ),
            maker_no AS (
                SELECT t.no_price AS price,
                       CASE WHEN m.result = 'no' THEN 1.0 ELSE 0.0 END AS won,
                       t.count AS contracts
                FROM '{self.trades_dir}/*.parquet' t
                INNER JOIN resolved_markets m ON t.ticker = m.ticker
                WHERE t.taker_side = 'yes'
            )
            SELECT 'YES' AS maker_side, price, won, contracts FROM maker_yes
            UNION ALL
            SELECT 'NO' AS maker_side, price, won, contracts FROM maker_no
            """
        ).df()

        price_ranges = [(1, 10), (11, 25), (26, 50), (51, 75), (76, 90), (91, 99)]
        results_list = []

        for low, high in price_ranges:
            yes_data = maker_direction[
                (maker_direction["maker_side"] == "YES")
                & (maker_direction["price"] >= low)
                & (maker_direction["price"] <= high)
            ].copy()
            no_data = maker_direction[
                (maker_direction["maker_side"] == "NO")
                & (maker_direction["price"] >= low)
                & (maker_direction["price"] <= high)
            ].copy()

            if len(yes_data) < 100 or len(no_data) < 100:
                continue

            yes_data["excess"] = yes_data["won"] - yes_data["price"] / 100
            no_data["excess"] = no_data["won"] - no_data["price"] / 100

            yes_excess = (yes_data["excess"] * yes_data["contracts"]).sum() / yes_data["contracts"].sum()
            no_excess = (no_data["excess"] * no_data["contracts"]).sum() / no_data["contracts"].sum()

            yes_sample = np.repeat(yes_data["excess"].values, yes_data["contracts"].astype(int).clip(upper=100).values)
            no_sample = np.repeat(no_data["excess"].values, no_data["contracts"].astype(int).clip(upper=100).values)

            if len(yes_sample) > 100_000:
                rng = np.random.default_rng(42)
                yes_sample = rng.choice(yes_sample, 100_000, replace=False)
            if len(no_sample) > 100_000:
                rng = np.random.default_rng(42)
                no_sample = rng.choice(no_sample, 100_000, replace=False)

            t_stat, p_value = ttest_ind(no_sample, yes_sample, equal_var=False)

            results_list.append({
                "price_range": f"{low}-{high}c",
                "yes_excess_pp": float(yes_excess * 100),
                "no_excess_pp": float(no_excess * 100),
                "diff_pp": float((no_excess - yes_excess) * 100),
                "t_statistic": float(t_stat),
                "p_value": float(p_value),
                "no_better": bool(no_excess > yes_excess),
            })

        return pd.DataFrame(results_list)

    @staticmethod
    def _cohens_d(group1: np.ndarray, group2: np.ndarray) -> float:
        n1, n2 = len(group1), len(group2)
        var1, var2 = np.var(group1, ddof=1), np.var(group2, ddof=1)
        pooled_std = np.sqrt(((n1 - 1) * var1 + (n2 - 1) * var2) / (n1 + n2 - 2))
        return float((np.mean(group1) - np.mean(group2)) / pooled_std) if pooled_std > 0 else 0.0
