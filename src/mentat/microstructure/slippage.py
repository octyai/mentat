# Slippage prediction model: estimate expected slippage from market conditions.
#
# Calibrates a model from historical execution data to predict slippage
# as a function of order size, spread, depth, and volatility.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class SlippageModelResult:
    """Result of slippage model calibration."""

    coefficients: dict[str, float]
    r_squared: float
    mae_ticks: float  # Mean absolute error in ticks (cents)
    n_observations: int
    feature_names: list[str] = field(default_factory=list)


@dataclass
class SlippagePrediction:
    """Predicted slippage for a given order."""

    predicted_slippage_ticks: float
    confidence_interval: tuple[float, float]  # 95% CI
    risk_level: str  # "low", "medium", "high"


def calibrate_slippage_model(
    order_sizes: np.ndarray,
    spreads_ticks: np.ndarray,
    depths: np.ndarray,
    volatilities: np.ndarray,
    actual_slippage_ticks: np.ndarray,
    *,
    min_observations: int = 20,
) -> SlippageModelResult:
    """Calibrate a slippage prediction model from execution data.

    Uses OLS regression:
        slippage_ticks = β₀ + β₁·log(size) + β₂·spread + β₃·(1/depth) + β₄·volatility + ε

    Args:
        order_sizes: Trade sizes (unsigned).
        spreads_ticks: Bid-ask spread in ticks (cents) at time of trade.
        depths: Market depth (sum of top-N levels) at time of trade.
        volatilities: Realized volatility (e.g., 24h) at time of trade.
        actual_slippage_ticks: Actual observed slippage in ticks (cents).
        min_observations: Minimum data points for calibration.

    Returns:
        SlippageModelResult with coefficients and fit statistics.
    """
    n = len(order_sizes)
    if n < min_observations:
        raise ValueError(f"Need at least {min_observations} observations, got {n}")

    # Build feature matrix
    log_size = np.log1p(np.abs(order_sizes))
    inv_depth = 1.0 / np.clip(depths, 1e-8, None)

    X = np.column_stack([
        np.ones(n),
        log_size,
        spreads_ticks,
        inv_depth,
        volatilities,
    ])

    feature_names = ["intercept", "log_size", "spread_ticks", "inv_depth", "volatility"]

    # Remove invalid rows
    y = actual_slippage_ticks
    mask = np.all(np.isfinite(X), axis=1) & np.isfinite(y)
    X = X[mask]
    y = y[mask]

    if len(y) < min_observations:
        raise ValueError(f"Only {len(y)} valid observations after filtering")

    # OLS
    try:
        beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
    except np.linalg.LinAlgError:
        raise ValueError("Regression failed (singular matrix)")

    # Fit statistics
    y_pred = X @ beta
    residuals = y - y_pred
    ss_res = float(np.sum(residuals ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    mae = float(np.mean(np.abs(residuals)))

    coefficients = {name: round(float(b), 6) for name, b in zip(feature_names, beta)}

    logger.info(
        "slippage model calibrated r2=%.4f mae=%.2f ticks n=%d",
        r_squared, mae, len(y),
    )

    return SlippageModelResult(
        coefficients=coefficients,
        r_squared=round(r_squared, 4),
        mae_ticks=round(mae, 2),
        n_observations=len(y),
        feature_names=feature_names,
    )


def predict_slippage(
    model: SlippageModelResult,
    order_size: float,
    spread_ticks: float,
    depth: float,
    volatility: float,
    *,
    residual_std: float | None = None,
) -> SlippagePrediction:
    """Predict slippage for a single order using a calibrated model.

    Args:
        model: Calibrated slippage model.
        order_size: Size of the order.
        spread_ticks: Current bid-ask spread in ticks (cents).
        depth: Current market depth.
        volatility: Current realized volatility.
        residual_std: Standard deviation of residuals (for CI). If None, uses MAE as proxy.

    Returns:
        SlippagePrediction with point estimate and confidence interval.
    """
    coef = model.coefficients
    predicted = (
        coef.get("intercept", 0)
        + coef.get("log_size", 0) * np.log1p(abs(order_size))
        + coef.get("spread_ticks", 0) * spread_ticks
        + coef.get("inv_depth", 0) * (1.0 / max(depth, 1e-8))
        + coef.get("volatility", 0) * volatility
    )

    # Confidence interval (approximate using residual std or MAE)
    std = residual_std if residual_std is not None else model.mae_ticks
    ci_low = predicted - 1.96 * std
    ci_high = predicted + 1.96 * std

    # Risk classification
    if predicted < 0.5:
        risk = "low"
    elif predicted < 2.0:
        risk = "medium"
    else:
        risk = "high"

    return SlippagePrediction(
        predicted_slippage_ticks=round(float(predicted), 2),
        confidence_interval=(round(float(ci_low), 2), round(float(ci_high), 2)),
        risk_level=risk,
    )
