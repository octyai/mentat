# Kyle's lambda estimation from order flow data.
#
# Kyle (1985) models price impact as: ΔP = λ · Q
# where λ measures the market's sensitivity to order flow (adverse selection).
# Higher λ = less liquid, more price impact per unit traded.

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class KyleLambdaResult:
    """Result of Kyle's lambda estimation."""

    lambda_estimate: float  # Price impact coefficient
    r_squared: float  # Regression R²
    t_statistic: float  # t-stat for lambda
    n_observations: int
    intercept: float  # Regression intercept
    std_error: float  # Standard error of lambda


def estimate_kyle_lambda(
    prices: np.ndarray,
    volumes: np.ndarray,
    sides: np.ndarray | None = None,
    *,
    min_observations: int = 30,
) -> KyleLambdaResult:
    """Estimate Kyle's lambda from price and volume data.

    Uses OLS regression: ΔP_t = α + λ · OFI_t + ε_t

    where OFI_t (order flow imbalance) = signed_volume_t.

    Args:
        prices: Array of mid-prices or trade prices.
        volumes: Array of trade volumes (unsigned).
        sides: Array of trade signs (+1 buy, -1 sell). If None, inferred via tick rule.
        min_observations: Minimum number of observations for valid estimation.

    Returns:
        KyleLambdaResult with lambda estimate and statistics.
    """
    if len(prices) < min_observations:
        raise ValueError(
            f"Need at least {min_observations} observations, got {len(prices)}"
        )

    if len(prices) != len(volumes):
        raise ValueError("prices and volumes must have the same length")

    # Compute price changes
    dp = np.diff(prices)

    # Compute signed order flow
    if sides is not None:
        if len(sides) != len(volumes):
            raise ValueError("sides must have same length as volumes")
        signed_vol = volumes[1:] * sides[1:]
    else:
        # Tick rule: sign based on price change direction
        signed_vol = volumes[1:] * np.sign(dp)

    # Remove NaN/inf
    mask = np.isfinite(dp) & np.isfinite(signed_vol) & (signed_vol != 0)
    dp = dp[mask]
    signed_vol = signed_vol[mask]

    if len(dp) < min_observations:
        raise ValueError(
            f"Only {len(dp)} valid observations after filtering (need {min_observations})"
        )

    # OLS regression: ΔP = α + λ · OFI + ε
    X = np.column_stack([np.ones(len(signed_vol)), signed_vol])
    try:
        beta, residuals, _, _ = np.linalg.lstsq(X, dp, rcond=None)
    except np.linalg.LinAlgError:
        raise ValueError("Regression failed (singular matrix)")

    intercept = float(beta[0])
    lambda_est = float(beta[1])

    # Compute R²
    ss_res = float(np.sum((dp - X @ beta) ** 2))
    ss_tot = float(np.sum((dp - np.mean(dp)) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0

    # Standard error and t-statistic
    n = len(dp)
    k = 2  # number of parameters
    mse = ss_res / max(n - k, 1)
    try:
        var_beta = mse * np.linalg.inv(X.T @ X)
        std_error = float(np.sqrt(max(var_beta[1, 1], 0)))
    except np.linalg.LinAlgError:
        std_error = 0.0

    t_stat = lambda_est / std_error if std_error > 0 else 0.0

    logger.info(
        "kyle lambda=%.6f r2=%.4f t=%.2f n=%d",
        lambda_est, r_squared, t_stat, n,
    )

    return KyleLambdaResult(
        lambda_estimate=round(lambda_est, 8),
        r_squared=round(r_squared, 4),
        t_statistic=round(t_stat, 4),
        n_observations=n,
        intercept=round(intercept, 8),
        std_error=round(std_error, 8),
    )


def rolling_kyle_lambda(
    prices: np.ndarray,
    volumes: np.ndarray,
    sides: np.ndarray | None = None,
    *,
    window: int = 100,
    min_observations: int = 30,
) -> list[dict[str, Any]]:
    """Compute rolling Kyle's lambda over a sliding window.

    Returns a list of dicts with index, lambda_estimate, and r_squared.
    """
    results: list[dict[str, Any]] = []
    n = len(prices)

    for i in range(window, n + 1):
        start = i - window
        try:
            result = estimate_kyle_lambda(
                prices[start:i],
                volumes[start:i],
                sides[start:i] if sides is not None else None,
                min_observations=min_observations,
            )
            results.append({
                "index": i - 1,
                "lambda_estimate": result.lambda_estimate,
                "r_squared": result.r_squared,
                "n_observations": result.n_observations,
            })
        except ValueError:
            continue

    return results
