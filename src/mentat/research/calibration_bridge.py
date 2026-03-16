"""Bridge between research calibration analyses and fair value estimation.

Provides empirical calibration adjustments based on win_rate_by_price analysis
data. Given a market price, adjusts it toward the historically observed win rate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class CalibrationCurve:
    """Empirical calibration mapping: price -> actual win rate."""

    venue: str
    prices: np.ndarray  # price levels (1-99)
    actual_win_rates: np.ndarray  # empirical win rates at each price
    total_trades: np.ndarray  # sample size at each price
    brier_score: float | None = None
    ece: float | None = None
    log_loss: float | None = None

    @classmethod
    def from_analysis_output(cls, output: Any, venue: str) -> CalibrationCurve | None:
        """Build a CalibrationCurve from a win_rate_by_price AnalysisOutput."""
        if output.data is None or output.data.empty:
            return None

        df = output.data
        required = {"price", "win_rate"}
        if not required.issubset(df.columns):
            return None

        prices = df["price"].values.astype(float)
        win_rates = df["win_rate"].values.astype(float)
        trades = df["total_trades"].values.astype(float) if "total_trades" in df.columns else np.ones(len(prices))

        meta = output.metadata or {}
        return cls(
            venue=venue,
            prices=prices,
            actual_win_rates=win_rates,
            total_trades=trades,
            brier_score=meta.get("brier_score"),
            ece=meta.get("ece"),
            log_loss=meta.get("log_loss"),
        )

    def adjust_probability(
        self,
        market_price_cents: float,
        blend_weight: float = 0.3,
        min_trades: int = 100,
    ) -> float:
        """Adjust a market price using the empirical calibration curve.

        Uses inverse-distance-weighted interpolation from the nearest calibration
        points, blended with the raw market-implied probability.

        Args:
            market_price_cents: Market price in cents (1-99).
            blend_weight: Weight given to the empirical adjustment (0-1).
                0 = pure market price, 1 = pure empirical.
            min_trades: Minimum trades at a price level to consider it reliable.

        Returns:
            Adjusted probability in [0, 1].
        """
        market_prob = market_price_cents / 100.0

        # Filter to well-sampled price levels
        mask = self.total_trades >= min_trades
        if not mask.any():
            return market_prob

        prices = self.prices[mask]
        win_rates = self.actual_win_rates[mask] / 100.0  # Convert to 0-1

        # Exact match
        exact = np.where(prices == market_price_cents)[0]
        if len(exact) > 0:
            empirical = float(win_rates[exact[0]])
        else:
            # Inverse-distance weighted interpolation
            distances = np.abs(prices - market_price_cents)
            # Use top-3 nearest neighbors
            k = min(3, len(prices))
            nearest_idx = np.argsort(distances)[:k]
            nearest_dist = distances[nearest_idx]
            nearest_rates = win_rates[nearest_idx]

            # Avoid division by zero for exact matches
            weights = 1.0 / np.maximum(nearest_dist, 0.5)
            empirical = float(np.average(nearest_rates, weights=weights))

        # Blend: (1-w) * market + w * empirical
        adjusted = (1.0 - blend_weight) * market_prob + blend_weight * empirical

        return max(0.001, min(0.999, adjusted))

    def calibration_bias_at(self, market_price_cents: float) -> float:
        """Get the calibration bias at a given price level.

        Returns (actual_win_rate - implied_probability) in percentage points.
        Positive = market underestimates, Negative = market overestimates.
        """
        implied = market_price_cents  # in cents = percentage
        mask = self.prices == market_price_cents
        if mask.any():
            return float(self.actual_win_rates[mask][0] - implied)

        # Interpolate
        if len(self.prices) < 2:
            return 0.0
        return float(np.interp(market_price_cents, self.prices, self.actual_win_rates) - implied)

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue": self.venue,
            "n_price_levels": len(self.prices),
            "brier_score": self.brier_score,
            "ece": self.ece,
            "log_loss": self.log_loss,
            "price_range": [float(self.prices.min()), float(self.prices.max())] if len(self.prices) > 0 else None,
        }


# ---------------------------------------------------------------------------
# Singleton cache for calibration curves
# ---------------------------------------------------------------------------

_calibration_curves: dict[str, CalibrationCurve] = {}


def set_calibration_curve(venue: str, curve: CalibrationCurve) -> None:
    """Cache a calibration curve for a venue."""
    _calibration_curves[venue] = curve
    logger.info("calibration curve set for %s (%d price levels, brier=%.4f)",
                venue, len(curve.prices), curve.brier_score or 0.0)


def get_calibration_curve(venue: str) -> CalibrationCurve | None:
    """Get cached calibration curve for a venue."""
    return _calibration_curves.get(venue)


def adjust_fair_probability(
    venue: str,
    market_price_cents: float,
    blend_weight: float = 0.3,
    min_trades: int = 100,
) -> float | None:
    """Adjust a market probability using the cached calibration curve.

    Returns None if no calibration data is available for the venue.
    """
    curve = _calibration_curves.get(venue)
    if curve is None:
        return None
    return curve.adjust_probability(market_price_cents, blend_weight, min_trades)


def reset_calibration_curves() -> None:
    """Clear all cached calibration curves (for tests)."""
    _calibration_curves.clear()
