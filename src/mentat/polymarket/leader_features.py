# Leader-level feature extraction for strategy classification.

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def compute_leader_features(df: pd.DataFrame) -> dict[str, Any]:
    """Extract aggregate features for leader strategy classification.

    Expects enriched DataFrame with columns from compute_polymarket_features.

    Returns:
        Dict of leader-level features.
    """
    n = len(df)
    if n == 0:
        return {"n_trades": 0}

    features: dict[str, Any] = {"n_trades": n}

    # ── Holding time distribution ──
    if "delta_t_ms" in df.columns:
        deltas = df["delta_t_ms"].values.astype(float)
        deltas = deltas[deltas > 0]
        if len(deltas) > 0:
            features["holding_time_med_ms"] = float(np.median(deltas))
            features["holding_time_mean_ms"] = float(np.mean(deltas))
            features["holding_time_cv"] = float(np.std(deltas) / max(np.mean(deltas), 1e-10))
        else:
            features["holding_time_med_ms"] = 0.0
            features["holding_time_mean_ms"] = 0.0
            features["holding_time_cv"] = 0.0

    # ── Momentum alignment (correlation of side with spot returns) ──
    side_numeric = np.where(df["side"] == "buy", 1.0, -1.0)
    features["buy_ratio"] = float(np.mean(side_numeric > 0))

    for ret_col in ["spot_return_1", "spot_return_5", "spot_return_15"]:
        if ret_col in df.columns:
            returns = df[ret_col].values
            valid = np.isfinite(returns) & np.isfinite(side_numeric)
            if valid.sum() > 5:
                corr = np.corrcoef(side_numeric[valid], returns[valid])[0, 1]
                features[f"momentum_corr_{ret_col}"] = round(float(corr), 4) if np.isfinite(corr) else 0.0
            else:
                features[f"momentum_corr_{ret_col}"] = 0.0

    # ── Mean reversion coupling (z-score at entry) ──
    if "spot_zscore_20" in df.columns:
        zscores = df["spot_zscore_20"].values
        valid_z = zscores[np.isfinite(zscores)]
        if len(valid_z) > 0:
            buy_mask = side_numeric > 0
            sell_mask = side_numeric < 0
            # Reversion: buy when z-score is negative (oversold), sell when positive
            buy_z = zscores[buy_mask & np.isfinite(zscores)]
            sell_z = zscores[sell_mask & np.isfinite(zscores)]
            features["reversion_buy_z_mean"] = round(float(buy_z.mean()), 4) if len(buy_z) > 0 else 0.0
            features["reversion_sell_z_mean"] = round(float(sell_z.mean()), 4) if len(sell_z) > 0 else 0.0
            # Reversion score: negative buy_z + positive sell_z → strong reversion signal
            features["reversion_score"] = round(
                float(-features["reversion_buy_z_mean"] + features["reversion_sell_z_mean"]) / 2, 4
            )
        else:
            features["reversion_score"] = 0.0

    # ── Strike proximity ──
    if "strike_distance_pct" in df.columns:
        sd = df["strike_distance_pct"].values
        valid_sd = sd[np.isfinite(sd)]
        if len(valid_sd) > 0:
            features["strike_proximity_mean"] = round(float(np.mean(valid_sd)), 4)
            features["strike_proximity_med"] = round(float(np.median(valid_sd)), 4)
        else:
            features["strike_proximity_mean"] = 0.0
            features["strike_proximity_med"] = 0.0

    # ── Time to expiry preference ──
    if "tau_years" in df.columns:
        tau = df["tau_years"].values
        valid_tau = tau[np.isfinite(tau) & (tau > 0)]
        if len(valid_tau) > 0:
            features["tau_mean"] = round(float(np.mean(valid_tau)), 6)
            features["tau_med"] = round(float(np.median(valid_tau)), 6)
        else:
            features["tau_mean"] = 0.0
            features["tau_med"] = 0.0

    # ── Volatility regime preference ──
    if "vol_regime_pctl" in df.columns:
        vp = df["vol_regime_pctl"].values
        valid_vp = vp[np.isfinite(vp)]
        if len(valid_vp) > 0:
            features["vol_pctl_mean"] = round(float(np.mean(valid_vp)), 4)
            features["vol_pctl_std"] = round(float(np.std(valid_vp)), 4)
            # High vol preference = trades in high-vol regimes
            features["high_vol_pct"] = round(float(np.mean(valid_vp > 0.7)), 4)
        else:
            features["vol_pctl_mean"] = 0.5
            features["vol_pctl_std"] = 0.0
            features["high_vol_pct"] = 0.0

    # ── Edge profile ──
    if "edge" in df.columns:
        edges = df["edge"].values
        valid_e = edges[np.isfinite(edges)]
        if len(valid_e) > 0:
            features["mean_edge"] = round(float(np.mean(valid_e)), 6)
            features["edge_positive_pct"] = round(float(np.mean(valid_e > 0)), 4)
        else:
            features["mean_edge"] = 0.0
            features["edge_positive_pct"] = 0.0

    # ── Win rate and PnL profile ──
    if "realized_pnl" in df.columns:
        pnls = df["realized_pnl"].values
        features["win_rate"] = round(float(np.mean(pnls > 0)), 4)
        features["payoff_ratio"] = round(
            float(np.abs(pnls[pnls > 0].mean()) / max(np.abs(pnls[pnls < 0].mean()), 1e-10)), 4
        ) if (pnls > 0).any() and (pnls < 0).any() else 0.0
        features["pnl_skew"] = round(float(pd.Series(pnls).skew()), 4) if len(pnls) > 2 else 0.0

    logger.info("computed %d leader features for %d trades", len(features), n)
    return features
