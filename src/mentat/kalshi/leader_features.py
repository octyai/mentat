# Kalshi leader-level feature extraction for strategy classification.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def compute_kalshi_leader_features(df: pd.DataFrame) -> dict[str, Any]:
    """Extract aggregate features for Kalshi leader strategy classification.

    Kalshi-specific features: category specialization, resolution accuracy,
    timing edge, flat-fee efficiency.

    Args:
        df: Enriched Kalshi trades DataFrame.

    Returns:
        Dict of leader-level features.
    """
    n = len(df)
    if n == 0:
        return {"n_trades": 0}

    features: dict[str, Any] = {"n_trades": n}

    # -- Category specialization --
    if "market_id" in df.columns:
        unique_markets = df["market_id"].nunique()
        features["n_markets"] = unique_markets
        features["market_concentration"] = round(1.0 / max(unique_markets, 1), 4)
    else:
        features["n_markets"] = 1
        features["market_concentration"] = 1.0

    # -- Timing features --
    if "expiry_proximity" in df.columns:
        prox = df["expiry_proximity"].values.astype(np.float64)
        valid_prox = prox[np.isfinite(prox)]
        if len(valid_prox) > 0:
            features["avg_entry_proximity"] = round(float(np.mean(valid_prox)), 4)
            features["late_entry_pct"] = round(float(np.mean(valid_prox > 0.8)), 4)
            features["early_entry_pct"] = round(float(np.mean(valid_prox < 0.2)), 4)
        else:
            features["avg_entry_proximity"] = 0.5
            features["late_entry_pct"] = 0.0
            features["early_entry_pct"] = 0.0
    else:
        features["avg_entry_proximity"] = 0.5
        features["late_entry_pct"] = 0.0
        features["early_entry_pct"] = 0.0

    # -- Edge profile --
    if "edge" in df.columns:
        edges = df["edge"].values
        valid_e = edges[np.isfinite(edges)]
        if len(valid_e) > 0:
            features["mean_edge"] = round(float(np.mean(valid_e)), 6)
            features["edge_positive_pct"] = round(float(np.mean(valid_e > 0)), 4)
            features["edge_std"] = round(float(np.std(valid_e)), 6)
        else:
            features["mean_edge"] = 0.0
            features["edge_positive_pct"] = 0.0
            features["edge_std"] = 0.0
    else:
        features["mean_edge"] = 0.0
        features["edge_positive_pct"] = 0.0
        features["edge_std"] = 0.0

    # -- Fee efficiency --
    if "fee_pct_of_price" in df.columns:
        fee_pct = df["fee_pct_of_price"].values
        valid_fee = fee_pct[np.isfinite(fee_pct)]
        if len(valid_fee) > 0:
            features["avg_fee_pct"] = round(float(np.mean(valid_fee)), 4)
            features["fee_drag"] = round(float(np.sum(valid_fee) / max(n, 1)), 4)
        else:
            features["avg_fee_pct"] = 0.0
            features["fee_drag"] = 0.0
    else:
        features["avg_fee_pct"] = 0.0
        features["fee_drag"] = 0.0

    # -- Resolution accuracy proxy --
    # Use edge sign as proxy for correct direction
    if "favorable" in df.columns:
        features["resolution_accuracy"] = round(float(df["favorable"].mean()), 4)
    else:
        features["resolution_accuracy"] = 0.5

    # -- Buy/sell balance --
    if "side" in df.columns:
        buy_pct = float((df["side"] == "buy").mean())
        features["buy_ratio"] = round(buy_pct, 4)
    else:
        features["buy_ratio"] = 0.5

    # -- Price preference --
    if "price" in df.columns:
        prices = df["price"].values
        features["avg_price"] = round(float(np.mean(prices)), 4)
        features["price_extremeness"] = round(float(np.mean(np.abs(prices - 0.5))), 4)
    else:
        features["avg_price"] = 0.5
        features["price_extremeness"] = 0.0

    # -- Size profile --
    if "size" in df.columns:
        sizes = df["size"].values
        features["avg_size"] = round(float(np.mean(sizes)), 2)
        features["size_consistency"] = round(
            1.0 - float(np.std(sizes) / max(np.mean(sizes), 1e-10)),
            4,
        ) if len(sizes) > 1 else 1.0
    else:
        features["avg_size"] = 1.0
        features["size_consistency"] = 1.0

    logger.info("computed %d kalshi leader features for %d trades", len(features), n)
    return features
