# Edge estimation: compare fair probability to market price, accounting for fees.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def compute_edge(
    fair_prob: float,
    market_price: float,
    side: str,
    fee_rate: float = 0.02,
) -> float:
    """Compute edge for a single trade.

    For buys (YES side): edge = fair_prob - (market_price + fee)
    For sells (NO side): edge = (market_price - fee) - fair_prob

    Positive edge → favorable; negative → adverse selection.

    Args:
        fair_prob: Model fair probability [0,1].
        market_price: Market price (implied prob) [0,1].
        side: "buy" or "sell".
        fee_rate: Taker fee as fraction.

    Returns:
        Edge value (can be negative).
    """
    if side == "buy":
        return fair_prob - (market_price + fee_rate)
    else:
        return (market_price - fee_rate) - fair_prob


def compute_trade_edges(
    df: pd.DataFrame,
    fee_rate: float = 0.02,
) -> pd.DataFrame:
    """Add edge column to trades DataFrame.

    Requires fair_prob and price columns.

    Args:
        df: DataFrame with fair_prob, price, side columns.
        fee_rate: Taker fee fraction.

    Returns:
        DataFrame with added edge, edge_ticks, and favorable columns.
    """
    out = df.copy()

    edges = np.array([
        compute_edge(fp, mp, s, fee_rate)
        for fp, mp, s in zip(out["fair_prob"], out["price"], out["side"])
    ])

    out["edge"] = edges
    out["edge_ticks"] = edges * 100  # ticks (cents)
    out["favorable"] = edges > 0

    return out


def edge_summary(df: pd.DataFrame) -> dict[str, Any]:
    """Compute summary statistics for trade edges.

    Args:
        df: DataFrame with edge, favorable, realized_pnl, and size columns.

    Returns:
        Dict with edge statistics.
    """
    if "edge" not in df.columns:
        return {"error": "no edge column found"}

    n_trades = len(df)
    if n_trades == 0:
        return {"n_trades": 0}

    edges = df["edge"].values
    favorable = df["favorable"].values if "favorable" in df.columns else edges > 0
    n_favorable = int(favorable.sum())
    n_adverse = n_trades - n_favorable

    # Edge-weighted by size
    if "size" in df.columns:
        total_size = df["size"].sum()
        edge_per_dollar = float(np.sum(edges * df["size"].values) / max(total_size, 1e-10))
    else:
        total_size = n_trades
        edge_per_dollar = float(edges.mean())

    # PnL comparison: favorable vs adverse trades
    pnl_favorable = float(df.loc[favorable, "realized_pnl"].sum()) if "realized_pnl" in df.columns else None
    pnl_adverse = float(df.loc[~favorable, "realized_pnl"].sum()) if "realized_pnl" in df.columns else None

    summary = {
        "n_trades": n_trades,
        "n_favorable": n_favorable,
        "n_adverse": n_adverse,
        "favorable_pct": round(100 * n_favorable / n_trades, 2),
        "mean_edge": round(float(edges.mean()), 6),
        "median_edge": round(float(np.median(edges)), 6),
        "std_edge": round(float(edges.std()), 6),
        "min_edge": round(float(edges.min()), 6),
        "max_edge": round(float(edges.max()), 6),
        "net_edge": round(float(edges.sum()), 6),
        "edge_per_dollar": round(edge_per_dollar, 6),
        "pnl_favorable_trades": pnl_favorable,
        "pnl_adverse_trades": pnl_adverse,
    }

    logger.info(
        "edge summary: n=%d favorable=%.1f%% mean_edge=%.4f",
        n_trades, summary["favorable_pct"], summary["mean_edge"],
    )
    return summary
