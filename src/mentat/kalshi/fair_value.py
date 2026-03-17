# Kalshi fair probability estimation with thin-market bias correction.

from __future__ import annotations

import logging
import math
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def estimate_kalshi_fair_prob(
    market_price: float,
    expiry_proximity: float = 0.5,
    trade_count: int = 100,
    category: str = "",
    calibration_blend_weight: float = 0.0,
) -> float:
    """Estimate fair probability for a Kalshi market.

    Applies corrections for:
    1. Thin-market bias: low trade count -> shrink toward 0.5
    2. Late-expiry mean-reversion: near expiry, extreme prices revert
    3. Category-specific adjustments (minimal for now)
    4. Empirical calibration blending (when calibration_blend_weight > 0)

    Args:
        market_price: Market price (0-1 scale).
        expiry_proximity: How close to expiry (0=start, 1=expiry).
        trade_count: Number of trades seen (liquidity proxy).
        category: Market category string.
        calibration_blend_weight: Weight for empirical calibration (0-1).
            0 = pure heuristic model, 1 = pure empirical. Default 0 (off).

    Returns:
        Fair probability estimate in [0, 1].
    """
    price = np.clip(market_price, 0.01, 0.99)

    # 1. Thin-market bias correction: shrink toward 0.5 based on trade count
    # More trades = more trust in market price
    liquidity_confidence = min(1.0, trade_count / 200.0)  # full confidence at 200+ trades
    shrunk = price * liquidity_confidence + 0.5 * (1 - liquidity_confidence)

    # 2. Late-expiry mean-reversion
    # Near expiry, extreme prices (close to 0 or 1) tend to revert toward outcome
    # Apply lighter shrinkage as expiry approaches -- market is more informative
    if expiry_proximity > 0.8:
        # Near expiry: trust market more (it has more information)
        reversion_strength = 0.0
    elif expiry_proximity > 0.5:
        # Mid-life: moderate reversion
        reversion_strength = 0.1 * (1 - expiry_proximity)
    else:
        # Early: stronger reversion (market may be thin/inefficient)
        reversion_strength = 0.15 * (1 - expiry_proximity)

    fair_prob = shrunk * (1 - reversion_strength) + 0.5 * reversion_strength
    fair_prob = float(np.clip(fair_prob, 0.01, 0.99))

    # 3. Empirical calibration blend
    if calibration_blend_weight > 0:
        try:
            from mentat.research.calibration_bridge import get_calibration_curve

            curve = get_calibration_curve("kalshi")
            if curve is not None:
                empirical = curve.adjust_probability(
                    float(price) * 100, blend_weight=1.0,
                )
                fair_prob = (
                    (1.0 - calibration_blend_weight) * fair_prob
                    + calibration_blend_weight * empirical
                )
                fair_prob = float(np.clip(fair_prob, 0.01, 0.99))
        except ImportError:
            pass

    return fair_prob


def compute_kalshi_fair_probabilities(
    df: pd.DataFrame,
    market_meta: Any | None = None,
    calibration_blend_weight: float = 0.0,
) -> pd.DataFrame:
    """Add fair_prob column to Kalshi trades DataFrame.

    Uses estimate_kalshi_fair_prob for each trade with contextual features.
    When ``calibration_blend_weight`` > 0 and a calibration curve is cached
    for Kalshi, the heuristic fair probability is blended with the empirical
    win-rate probability.

    Args:
        df: Trades DataFrame with ``price`` column (0-1 scale).
        market_meta: Optional market metadata (category used for adjustments).
        calibration_blend_weight: Weight for empirical calibration (0-1).
            0 = pure heuristic model, 1 = pure empirical. Default 0 (off).
    """
    out = df.copy()
    if len(out) == 0:
        out["fair_prob"] = pd.Series(dtype=float)
        return out

    prices = out["price"].values.astype(np.float64)
    n = len(prices)

    # Expiry proximity
    if "expiry_proximity" in out.columns:
        proximity = out["expiry_proximity"].values.astype(np.float64)
    else:
        proximity = np.full(n, 0.5)

    # Trade count as running total
    trade_counts = np.arange(1, n + 1)

    category = ""
    if market_meta is not None:
        category = getattr(market_meta, "category", "")

    fair_probs = np.array([
        estimate_kalshi_fair_prob(p, ep, tc, category, calibration_blend_weight)
        for p, ep, tc in zip(prices, proximity, trade_counts)
    ])

    if calibration_blend_weight > 0:
        out["fair_prob_model"] = np.array([
            estimate_kalshi_fair_prob(p, ep, tc, category, 0.0)
            for p, ep, tc in zip(prices, proximity, trade_counts)
        ])

    out["fair_prob"] = fair_probs
    out["implied_prob"] = prices  # market price IS implied prob for binary

    logger.info("computed kalshi fair probabilities for %d trades, mean_fair=%.3f", n, fair_probs.mean())
    return out
