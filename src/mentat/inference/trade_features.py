# Trade feature library: compute features from normalized trade events for hypothesis testing.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────
# Time features
# ──────────────────────────────────────────────────────────


def compute_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add time-based features to trade events.

    Requires output of ``derive_time_fields()`` (hour, dow, session, delta_t_ms).

    Adds:
        - hour_sin, hour_cos: circular encoding of hour
        - dow_sin, dow_cos: circular encoding of day-of-week
        - is_weekend: 1 if Saturday/Sunday
        - log_delta_t: log(1 + delta_t_ms)
    """
    out = df.copy()

    # Circular encoding
    out["hour_sin"] = np.sin(2 * np.pi * out["hour"] / 24)
    out["hour_cos"] = np.cos(2 * np.pi * out["hour"] / 24)
    out["dow_sin"] = np.sin(2 * np.pi * out["dow"] / 7)
    out["dow_cos"] = np.cos(2 * np.pi * out["dow"] / 7)

    # Weekend flag
    out["is_weekend"] = (out["dow"] >= 5).astype(int)

    # Log inter-trade interval
    out["log_delta_t"] = np.log1p(out["delta_t_ms"].clip(lower=0).astype(float))

    return out


# ──────────────────────────────────────────────────────────
# Market features
# ──────────────────────────────────────────────────────────


def compute_market_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add market-level features to trade events.

    Adds:
        - moneyness: distance from 0.5 (for prediction markets with price in [0,1])
        - implied_prob: price as implied probability (for YES side)
        - position_value: price * size
        - pnl_pct: realized_pnl / position_value
    """
    out = df.copy()

    # Moneyness (distance from 0.5 for binary markets)
    out["moneyness"] = (out["price"] - 0.5).abs()

    # Implied probability
    out["implied_prob"] = np.where(
        out["side"] == "buy",
        out["price"],
        1.0 - out["price"],
    )

    # Position value
    out["position_value"] = out["price"] * out["size"]
    out["position_value"] = out["position_value"].replace(0.0, np.nan)

    # PnL percentage
    out["pnl_pct"] = out["realized_pnl"] / out["position_value"]
    out["pnl_pct"] = out["pnl_pct"].fillna(0.0)

    return out


# ──────────────────────────────────────────────────────────
# Spot-linked features (when spot price data is joined)
# ──────────────────────────────────────────────────────────


def compute_spot_features(
    df: pd.DataFrame,
    spot_prices: pd.Series | np.ndarray,
    spot_timestamps: pd.Series | np.ndarray,
    horizons: list[int] | None = None,
) -> pd.DataFrame:
    """Add spot-linked features by joining trade timestamps to spot price series.

    Args:
        df: Trade events with event_ts_ms.
        spot_prices: Spot price series.
        spot_timestamps: Timestamps (ms) aligned with spot_prices.
        horizons: Return lookback windows in number of bars (default: [1, 5, 15, 60]).

    Adds:
        - spot_price: nearest spot price at trade time
        - spot_return_{h}: return over last h bars
        - spot_rv_20: 20-bar realized volatility
        - spot_zscore_20: z-score of spot price vs 20-bar mean/std
    """
    if horizons is None:
        horizons = [1, 5, 15, 60]

    out = df.copy()

    spot_ts = np.asarray(spot_timestamps, dtype=np.int64)
    spot_px = np.asarray(spot_prices, dtype=np.float64)

    # Merge: for each trade, find nearest spot bar
    trade_ts = out["event_ts_ms"].values
    idx = np.searchsorted(spot_ts, trade_ts, side="right") - 1
    idx = np.clip(idx, 0, len(spot_px) - 1)

    out["spot_price"] = spot_px[idx]

    # Returns at horizons
    spot_returns = np.diff(np.log(np.maximum(spot_px, 1e-10)))
    spot_returns = np.concatenate([[0.0], spot_returns])

    for h in horizons:
        # Cumulative return over last h bars
        cum_ret = np.zeros(len(spot_px))
        for i in range(len(spot_px)):
            start = max(0, i - h)
            if spot_px[start] > 0:
                cum_ret[i] = (spot_px[i] / spot_px[start]) - 1.0
        out[f"spot_return_{h}"] = cum_ret[idx]

    # Realized volatility (20-bar)
    rv = pd.Series(spot_returns).rolling(20, min_periods=2).std().fillna(0.0).values
    out["spot_rv_20"] = rv[idx]

    # Z-score (20-bar)
    spot_mean = pd.Series(spot_px).rolling(20, min_periods=2).mean().fillna(spot_px[0]).values
    spot_std = pd.Series(spot_px).rolling(20, min_periods=2).std().fillna(1.0).values
    spot_std = np.maximum(spot_std, 1e-10)
    zscore = (spot_px - spot_mean) / spot_std
    out["spot_zscore_20"] = zscore[idx]

    return out


# ──────────────────────────────────────────────────────────
# Aggregated feature matrix
# ──────────────────────────────────────────────────────────

# Standard feature columns produced by time + market features
TRADE_FEATURE_NAMES = [
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "is_weekend",
    "log_delta_t",
    "moneyness",
    "implied_prob",
    "pnl_pct",
]

SPOT_FEATURE_NAMES = [
    "spot_return_1",
    "spot_return_5",
    "spot_return_15",
    "spot_return_60",
    "spot_rv_20",
    "spot_zscore_20",
]


def compute_all_trade_features(
    df: pd.DataFrame,
    spot_prices: pd.Series | np.ndarray | None = None,
    spot_timestamps: pd.Series | np.ndarray | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Compute all trade features and return (enriched_df, feature_names).

    Applies time features and market features. If spot data is provided,
    also adds spot-linked features.
    """
    from mentat.inference.schema import derive_time_fields

    enriched = derive_time_fields(df)
    enriched = compute_time_features(enriched)
    enriched = compute_market_features(enriched)

    feature_names = list(TRADE_FEATURE_NAMES)

    if spot_prices is not None and spot_timestamps is not None:
        enriched = compute_spot_features(enriched, spot_prices, spot_timestamps)
        feature_names += SPOT_FEATURE_NAMES

    logger.info("computed %d trade features for %d events", len(feature_names), len(enriched))
    return enriched, feature_names
