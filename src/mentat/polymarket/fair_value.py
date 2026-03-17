# Fair probability model for Polymarket binary-outcome strike markets.

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class MarketMeta:
    """Metadata for a single Polymarket market."""

    strike: float  # e.g., 50_000 for "BTC above 50k"
    expiry_ts_ms: int  # settlement timestamp in milliseconds
    settlement_rule: str = "above"  # "above" or "below"
    tick_size: float = 0.01
    fee_rate: float = 0.02  # taker fee as fraction (2% default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strike": self.strike,
            "expiry_ts_ms": self.expiry_ts_ms,
            "settlement_rule": self.settlement_rule,
            "tick_size": self.tick_size,
            "fee_rate": self.fee_rate,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MarketMeta:
        return cls(
            strike=float(data["strike"]),
            expiry_ts_ms=int(data["expiry_ts_ms"]),
            settlement_rule=data.get("settlement_rule", "above"),
            tick_size=float(data.get("tick_size", 0.01)),
            fee_rate=float(data.get("fee_rate", 0.02)),
        )


def load_market_meta(path_or_data: Any) -> MarketMeta:
    """Load MarketMeta from a file path (JSON) or a dict."""
    import json
    from pathlib import Path

    if isinstance(path_or_data, (str, Path)):
        data = json.loads(Path(path_or_data).read_text())
    else:
        data = path_or_data
    return MarketMeta.from_dict(data)


# ──── Realized volatility estimation ────


def estimate_realized_vol(
    spot_prices: np.ndarray,
    window: int = 20,
    annualization_factor: float = 365.25 * 24,
) -> np.ndarray:
    """Estimate annualized realized volatility from spot price series.

    Args:
        spot_prices: Array of spot prices (chronological).
        window: Rolling window for std computation.
        annualization_factor: Scale factor to annualize (default: hourly bars → annual).

    Returns:
        Array of annualized realized vol estimates (same length as input, NaN-padded).
    """
    prices = np.asarray(spot_prices, dtype=np.float64)
    log_returns = np.diff(np.log(np.maximum(prices, 1e-10)))
    log_returns = np.concatenate([[np.nan], log_returns])

    rv = pd.Series(log_returns).rolling(window, min_periods=2).std().values
    rv_annualized = rv * math.sqrt(annualization_factor)

    return rv_annualized


# ──── Lognormal fair probability ────


def lognormal_fair_prob(
    spot: float,
    strike: float,
    tau_years: float,
    sigma: float,
    mu: float = 0.0,
) -> float:
    """Compute P(S_T > strike) under lognormal model.

    Uses: P(S_T > X) = 1 - Φ((ln(X/S) - (μ - σ²/2)τ) / (σ√τ))

    Args:
        spot: Current spot price.
        strike: Strike price.
        tau_years: Time to expiry in years.
        sigma: Annualized volatility.
        mu: Drift (default 0 for short horizons).

    Returns:
        Fair probability in [0, 1].
    """
    if spot <= 0 or strike <= 0 or sigma <= 0:
        return 0.5  # degenerate case
    if tau_years <= 0:
        # At expiry: deterministic
        return 1.0 if spot > strike else 0.0

    sqrt_tau = math.sqrt(tau_years)
    d = (math.log(strike / spot) - (mu - 0.5 * sigma**2) * tau_years) / (sigma * sqrt_tau)
    return float(1.0 - stats.norm.cdf(d))


def compute_fair_probabilities(
    trades_df: pd.DataFrame,
    market_meta: MarketMeta,
    spot_prices: np.ndarray,
    spot_timestamps: np.ndarray,
    vol_window: int = 20,
    annualization_factor: float = 365.25 * 24,
    calibration_blend_weight: float = 0.0,
) -> pd.DataFrame:
    """Add fair_prob column to trades DataFrame.

    For each trade, computes the fair probability of the market settling YES
    based on the lognormal model using the nearest spot price and realized vol
    at the time of the trade.

    When ``calibration_blend_weight`` > 0 and a calibration curve is available
    for Polymarket, the model-based fair probability is blended with the
    empirical win-rate probability from the research calibration module.

    Args:
        trades_df: DataFrame with event_ts_ms column.
        market_meta: Market metadata (strike, expiry, settlement rule).
        spot_prices: Spot price time series.
        spot_timestamps: Timestamps (ms) aligned with spot_prices.
        vol_window: Window for realized vol estimation.
        annualization_factor: Annualization factor for vol.
        calibration_blend_weight: Weight for empirical calibration (0-1).
            0 = pure model, 1 = pure empirical. Default 0 (off).

    Returns:
        DataFrame with added fair_prob column (and fair_prob_model when
        calibration is active).
    """
    out = trades_df.copy()

    spot_ts = np.asarray(spot_timestamps, dtype=np.int64)
    spot_px = np.asarray(spot_prices, dtype=np.float64)

    # Realized vol series
    rv = estimate_realized_vol(spot_px, window=vol_window, annualization_factor=annualization_factor)

    # For each trade, look up nearest spot price and vol
    trade_ts = out["event_ts_ms"].values.astype(np.int64)
    idx = np.searchsorted(spot_ts, trade_ts, side="right") - 1
    idx = np.clip(idx, 0, len(spot_px) - 1)

    spots_at_trade = spot_px[idx]
    vols_at_trade = rv[idx]

    # Time to expiry in years
    ms_per_year = 365.25 * 24 * 3600 * 1000
    tau_ms = np.maximum(market_meta.expiry_ts_ms - trade_ts, 0).astype(np.float64)
    tau_years = tau_ms / ms_per_year

    out["spot_at_trade"] = spots_at_trade
    out["vol_at_trade"] = np.nan_to_num(vols_at_trade, nan=0.3)
    out["tau_years"] = tau_years

    # Compute fair probability for each trade
    fair_probs = np.array([
        lognormal_fair_prob(s, market_meta.strike, t, v)
        for s, t, v in zip(spots_at_trade, tau_years, np.nan_to_num(vols_at_trade, nan=0.3))
    ])

    # If settlement rule is "below", flip
    if market_meta.settlement_rule == "below":
        fair_probs = 1.0 - fair_probs

    # Blend with empirical calibration when requested and available
    if calibration_blend_weight > 0 and "price" in out.columns:
        out["fair_prob_model"] = fair_probs
        try:
            from mentat.research.calibration_bridge import get_calibration_curve

            curve = get_calibration_curve("polymarket")
            if curve is not None:
                market_prices = out["price"].values.astype(np.float64)
                empirical = np.array([
                    curve.adjust_probability(p * 100, blend_weight=1.0)
                    for p in market_prices
                ])
                fair_probs = (
                    (1.0 - calibration_blend_weight) * fair_probs
                    + calibration_blend_weight * empirical
                )
                logger.info(
                    "applied polymarket calibration blend (weight=%.2f, mean_empirical=%.3f)",
                    calibration_blend_weight, empirical.mean(),
                )
        except ImportError:
            logger.debug("research module not available, skipping calibration blend")

    out["fair_prob"] = fair_probs

    logger.info(
        "computed fair probabilities for %d trades, strike=%.1f, mean_fair=%.3f",
        len(out), market_meta.strike, fair_probs.mean(),
    )
    return out
