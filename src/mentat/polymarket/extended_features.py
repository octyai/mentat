# Extended leader features for ML classification.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Feature names for ML model
EXTENDED_FEATURE_NAMES = [
    # Base leader features
    "n_trades",
    "holding_time_median",
    "holding_time_mean",
    "holding_time_cv",
    "momentum_corr_spot_return_1",
    "momentum_corr_spot_return_5",
    "momentum_corr_spot_return_15",
    "reversion_score",
    "z_score_at_entry_mean",
    "strike_proximity_mean",
    "strike_proximity_med",
    "tau_mean",
    "tau_med",
    "high_vol_pct",
    "mean_edge",
    "edge_positive_pct",
    "win_rate",
    "payoff_ratio",
    # Extended features
    "trade_size_mean",
    "trade_size_std",
    "trade_size_skew",
    "pnl_q25",
    "pnl_q50",
    "pnl_q75",
    "pnl_iqr",
    "session_count",
    "session_entropy",
    "buy_ratio",
    "avg_trades_per_session",
]


def compute_extended_leader_features(
    trades_df: pd.DataFrame,
    base_features: dict[str, Any],
) -> dict[str, float]:
    """Compute extended features for ML classification.

    Augments base leader features with:
    - Trade size distribution (mean, std, skew)
    - PnL quantiles (Q25, Q50, Q75, IQR)
    - Session entropy (trading regularity)
    - Buy/sell ratio

    Args:
        trades_df: Enriched trades DataFrame.
        base_features: Dict from compute_leader_features().

    Returns:
        Dict of all extended feature values.
    """
    features: dict[str, float] = {}

    # Copy base features
    for key in EXTENDED_FEATURE_NAMES:
        if key in base_features:
            val = base_features[key]
            features[key] = float(val) if val is not None else 0.0

    # Trade size distribution
    if "size" in trades_df.columns and len(trades_df) > 0:
        sizes = trades_df["size"].values.astype(float)
        features["trade_size_mean"] = float(np.mean(sizes))
        features["trade_size_std"] = float(np.std(sizes)) if len(sizes) > 1 else 0.0
        features["trade_size_skew"] = float(pd.Series(sizes).skew()) if len(sizes) > 2 else 0.0
    else:
        features.setdefault("trade_size_mean", 0.0)
        features.setdefault("trade_size_std", 0.0)
        features.setdefault("trade_size_skew", 0.0)

    # PnL quantiles
    if "pnl_pct" in trades_df.columns and len(trades_df) > 0:
        pnl = trades_df["pnl_pct"].dropna().values.astype(float)
        if len(pnl) > 0:
            features["pnl_q25"] = float(np.percentile(pnl, 25))
            features["pnl_q50"] = float(np.percentile(pnl, 50))
            features["pnl_q75"] = float(np.percentile(pnl, 75))
            features["pnl_iqr"] = features["pnl_q75"] - features["pnl_q25"]
        else:
            features.setdefault("pnl_q25", 0.0)
            features.setdefault("pnl_q50", 0.0)
            features.setdefault("pnl_q75", 0.0)
            features.setdefault("pnl_iqr", 0.0)
    else:
        features.setdefault("pnl_q25", 0.0)
        features.setdefault("pnl_q50", 0.0)
        features.setdefault("pnl_q75", 0.0)
        features.setdefault("pnl_iqr", 0.0)

    # Session analysis (group by hour)
    if "event_ts_ms" in trades_df.columns and len(trades_df) > 0:
        ts = trades_df["event_ts_ms"].values
        hours = (ts // 3_600_000).astype(int)
        unique_hours = np.unique(hours)
        session_count = len(unique_hours)
        features["session_count"] = float(session_count)

        # Session entropy
        if session_count > 1:
            counts = np.bincount(hours - hours.min())
            counts = counts[counts > 0]
            probs = counts / counts.sum()
            entropy = -np.sum(probs * np.log2(probs + 1e-10))
            max_entropy = np.log2(session_count)
            features["session_entropy"] = float(entropy / max_entropy) if max_entropy > 0 else 0.0
        else:
            features["session_entropy"] = 0.0

        features["avg_trades_per_session"] = float(len(trades_df)) / max(session_count, 1)
    else:
        features.setdefault("session_count", 0.0)
        features.setdefault("session_entropy", 0.0)
        features.setdefault("avg_trades_per_session", 0.0)

    # Buy ratio
    if "side" in trades_df.columns and len(trades_df) > 0:
        buy_count = (trades_df["side"].str.lower() == "buy").sum()
        features["buy_ratio"] = float(buy_count) / len(trades_df)
    else:
        features.setdefault("buy_ratio", 0.5)

    # Fill any missing with 0.0
    for key in EXTENDED_FEATURE_NAMES:
        features.setdefault(key, 0.0)

    return features
