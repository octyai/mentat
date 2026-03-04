# Polymarket-specific feature engineering: extends trade_features with probability and edge features.

from __future__ import annotations

import logging
import math
from typing import Any

import numpy as np
import pandas as pd

from mentat.polymarket.fair_value import MarketMeta, compute_fair_probabilities
from mentat.polymarket.edge import compute_trade_edges

logger = logging.getLogger(__name__)

# Polymarket-specific feature columns
POLYMARKET_FEATURE_NAMES = [
    "strike_distance",
    "strike_distance_pct",
    "tau_years",
    "time_decay_accel",
    "fair_prob",
    "edge",
    "vol_regime_pctl",
]


def compute_polymarket_features(
    trades_df: pd.DataFrame,
    market_meta: MarketMeta,
    spot_prices: np.ndarray,
    spot_timestamps: np.ndarray,
    vol_window: int = 20,
    annualization_factor: float = 365.25 * 24,
) -> tuple[pd.DataFrame, list[str]]:
    """Compute Polymarket-specific features for trade events.

    Adds fair probability, edge, strike distance, time decay, and volatility
    regime features on top of the standard trade features.

    Args:
        trades_df: DataFrame with event_ts_ms, price, side, size, realized_pnl columns.
        market_meta: Market metadata (strike, expiry, fee_rate).
        spot_prices: Spot price time series.
        spot_timestamps: Timestamps (ms) aligned with spot_prices.
        vol_window: Window for realized vol estimation.
        annualization_factor: Annualization factor for vol.

    Returns:
        (enriched_df, feature_names) tuple.
    """
    from mentat.inference.schema import derive_time_fields, normalize_polymarket_trades
    from mentat.inference.trade_features import (
        TRADE_FEATURE_NAMES,
        compute_market_features,
        compute_time_features,
    )

    # Normalize first if needed
    if "event_ts_ms" not in trades_df.columns:
        trades_df = normalize_polymarket_trades(trades_df)

    # Standard time + market features
    enriched = derive_time_fields(trades_df)
    enriched = compute_time_features(enriched)
    enriched = compute_market_features(enriched)

    # Fair probability
    enriched = compute_fair_probabilities(
        enriched, market_meta, spot_prices, spot_timestamps,
        vol_window=vol_window, annualization_factor=annualization_factor,
    )

    # Edge
    enriched = compute_trade_edges(enriched, fee_rate=market_meta.fee_rate)

    spot_px = np.asarray(spot_prices, dtype=np.float64)

    # Strike distance features
    enriched["strike_distance"] = np.abs(enriched["spot_at_trade"] - market_meta.strike)
    enriched["strike_distance_pct"] = enriched["strike_distance"] / np.maximum(enriched["spot_at_trade"], 1e-10)

    # Time decay acceleration: 1/sqrt(tau) — accelerates as expiry approaches
    enriched["time_decay_accel"] = 1.0 / np.sqrt(np.maximum(enriched["tau_years"], 1e-10))
    # Cap at a reasonable max to avoid inf
    enriched["time_decay_accel"] = enriched["time_decay_accel"].clip(upper=100.0)

    # Volatility regime percentile (rolling percentile rank of current vol vs history)
    vol_series = enriched["vol_at_trade"].values
    vol_pctl = np.zeros(len(vol_series))
    for i in range(len(vol_series)):
        window_start = max(0, i - 50)
        window = vol_series[window_start:i + 1]
        if len(window) > 1:
            vol_pctl[i] = float(np.sum(window <= vol_series[i])) / len(window)
        else:
            vol_pctl[i] = 0.5
    enriched["vol_regime_pctl"] = vol_pctl

    # Exclude leaky features
    leaky = {"pnl_pct"}
    safe_trade_features = [f for f in TRADE_FEATURE_NAMES if f not in leaky]

    feature_names = safe_trade_features + POLYMARKET_FEATURE_NAMES

    logger.info(
        "computed %d polymarket features for %d trades",
        len(feature_names), len(enriched),
    )
    return enriched, feature_names
