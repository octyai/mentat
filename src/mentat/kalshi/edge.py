# Kalshi edge model: flat-fee edge computation.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def compute_kalshi_edge(
    fair_prob: float,
    market_price: float,
    side: str,
    fee_per_contract: float = 0.07,
) -> float:
    """Compute edge for a single Kalshi trade.

    Kalshi uses flat fees ($0.07/contract), not percentage-based.

    For buys: edge = fair_prob - market_price - fee_per_contract
    For sells: edge = (1 - fair_prob) - (1 - market_price) - fee_per_contract
              = market_price - fair_prob - fee_per_contract

    Positive edge -> favorable trade.
    """
    if side == "buy":
        return fair_prob - market_price - fee_per_contract
    else:
        return market_price - fair_prob - fee_per_contract


def compute_kalshi_trade_edges(
    df: pd.DataFrame,
    fee_per_contract: float = 0.07,
) -> pd.DataFrame:
    """Add edge columns to Kalshi trades DataFrame.

    Requires fair_prob and price columns.
    """
    out = df.copy()
    if "fair_prob" not in out.columns:
        out["edge"] = 0.0
        out["edge_ticks"] = 0.0
        out["favorable"] = False
        return out

    edges = np.array([
        compute_kalshi_edge(fp, mp, s, fee_per_contract)
        for fp, mp, s in zip(out["fair_prob"], out["price"], out["side"])
    ])

    out["edge"] = edges
    out["edge_ticks"] = edges * 100  # ticks (cents)
    out["favorable"] = edges > 0

    return out


def kalshi_edge_summary(df: pd.DataFrame) -> dict[str, Any]:
    """Compute summary statistics for Kalshi trade edges.

    Same structure as polymarket edge_summary but with flat-fee context.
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

    mean_edge = float(edges.mean())
    total_fee = n_trades * 0.07
    net_edge = float(edges.sum())

    # Break-even analysis: how many ticks of edge needed to cover fee
    prices = df["price"].values if "price" in df.columns else np.full(n_trades, 0.5)
    avg_price = float(prices.mean())
    breakeven_edge = 0.07 / max(avg_price, 0.01)

    summary = {
        "n_trades": n_trades,
        "n_favorable": n_favorable,
        "n_adverse": n_adverse,
        "favorable_pct": round(100 * n_favorable / n_trades, 2),
        "mean_edge": round(mean_edge, 6),
        "median_edge": round(float(np.median(edges)), 6),
        "std_edge": round(float(edges.std()), 6),
        "min_edge": round(float(edges.min()), 6),
        "max_edge": round(float(edges.max()), 6),
        "net_edge": round(net_edge, 6),
        "total_fee": round(total_fee, 2),
        "breakeven_edge": round(breakeven_edge, 4),
        "avg_price": round(avg_price, 4),
        "fee_model": "flat",
        "fee_per_contract": 0.07,
    }

    logger.info(
        "kalshi edge summary: n=%d favorable=%.1f%% mean_edge=%.4f breakeven=%.4f",
        n_trades, summary["favorable_pct"], mean_edge, breakeven_edge,
    )
    return summary
