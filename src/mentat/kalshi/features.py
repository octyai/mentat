# Kalshi-specific feature engineering.

from __future__ import annotations

import logging
import math
from typing import Any

import numpy as np
import pandas as pd

from mentat.kalshi import KalshiMarketMeta

logger = logging.getLogger(__name__)

KALSHI_FEATURE_NAMES = [
    "implied_prob",
    "mid_distance",
    "fee_pct_of_price",
    "expiry_proximity",
    "decay_acceleration",
    "settlement_imminence",
    "category_encoded",
    "trade_intensity",
    "price_momentum_5",
    "price_volatility_10",
    "buy_sell_ratio",
    "size_zscore",
]


def compute_kalshi_features(
    df: pd.DataFrame,
    market_meta: KalshiMarketMeta | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Compute Kalshi-specific features for each trade.

    Args:
        df: Canonical Kalshi trades DataFrame (from load_kalshi_trades).
        market_meta: Optional market metadata for expiry-based features.

    Returns:
        (enriched_df, feature_names) tuple.
    """
    out = df.copy()
    n = len(out)
    if n == 0:
        return out, KALSHI_FEATURE_NAMES

    prices = out["price"].values.astype(np.float64)

    # Implied probability (= market price for binary event)
    out["implied_prob"] = prices

    # Mid-distance from 0.5 (extremeness)
    out["mid_distance"] = np.abs(prices - 0.5)

    # Fee as % of price: $0.07 / price (high for cheap contracts)
    fee = market_meta.fee_per_contract if market_meta else 0.07
    safe_prices = np.maximum(prices, 0.01)
    out["fee_pct_of_price"] = fee / safe_prices

    # Expiry proximity (0-1 scale, 1 = at expiry)
    if market_meta and market_meta.expiry_ts_ms > 0 and "event_ts_ms" in out.columns:
        ts = out["event_ts_ms"].values.astype(np.float64)
        first_ts = ts.min() if len(ts) > 0 else 0
        total_span = max(float(market_meta.expiry_ts_ms - first_ts), 1.0)
        elapsed = np.maximum(ts - first_ts, 0)
        out["expiry_proximity"] = np.clip(elapsed / total_span, 0, 1)
    else:
        out["expiry_proximity"] = 0.5

    # Decay acceleration: second derivative of expiry proximity
    proximity = out["expiry_proximity"].values
    if len(proximity) >= 3:
        first_diff = np.diff(proximity)
        second_diff = np.diff(first_diff)
        out["decay_acceleration"] = np.concatenate([[0.0, 0.0], second_diff])
    else:
        out["decay_acceleration"] = 0.0

    # Settlement imminence: 1 if within last 10% of time span
    out["settlement_imminence"] = (proximity > 0.9).astype(float)

    # Category encoding (simple hash for now)
    if market_meta and market_meta.category:
        cat_hash = hash(market_meta.category) % 100 / 100.0
    else:
        cat_hash = 0.5
    out["category_encoded"] = cat_hash

    # Trade intensity (rolling count over last 10 trades)
    out["trade_intensity"] = pd.Series(range(n)).rolling(10, min_periods=1).count().values / 10.0

    # Price momentum (5-trade lookback)
    out["price_momentum_5"] = pd.Series(prices).diff(5).fillna(0.0).values

    # Price volatility (10-trade rolling std)
    out["price_volatility_10"] = pd.Series(prices).rolling(10, min_periods=2).std().fillna(0.0).values

    # Buy/sell ratio (rolling 20-trade window)
    is_buy = (out["side"] == "buy").astype(float)
    out["buy_sell_ratio"] = pd.Series(is_buy.values).rolling(20, min_periods=1).mean().values

    # Size z-score
    sizes = out["size"].values.astype(np.float64)
    mean_size = sizes.mean() if len(sizes) > 0 else 1.0
    std_size = sizes.std() if len(sizes) > 1 else 1.0
    out["size_zscore"] = (sizes - mean_size) / max(std_size, 1e-10)

    feature_names = list(KALSHI_FEATURE_NAMES)
    logger.info("computed %d kalshi features for %d trades", len(feature_names), n)
    return out, feature_names
