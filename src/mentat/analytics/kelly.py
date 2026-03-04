"""Kelly criterion position sizing: full, fractional, and general Kelly.

Theory: Kelly fraction maximizes log-growth of wealth.
  Binary case: f* = (p*b - q) / b  where p=win_rate, q=1-p, b=payoff_ratio
  General case: f* = E[R] / E[R^2]  (mean-variance approximation)
  Fractional Kelly: f = fraction * f*  (reduces variance at cost of growth)
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class KellyResult:
    """Result of Kelly criterion calculation."""
    full_kelly_fraction: float  # Optimal fraction (f*)
    half_kelly_fraction: float  # f*/2 (common conservative choice)
    fractional_kelly: float  # fraction * f* (user-specified fraction)
    fraction_used: float  # The fractional multiplier applied
    edge: float  # Expected edge per unit bet
    method: str  # "binary" or "general"
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "full_kelly_fraction": round(self.full_kelly_fraction, 6),
            "half_kelly_fraction": round(self.half_kelly_fraction, 6),
            "fractional_kelly": round(self.fractional_kelly, 6),
            "fraction_used": self.fraction_used,
            "edge": round(self.edge, 6),
            "method": self.method,
            "details": self.details,
        }


def compute_kelly_binary(
    win_rate: float,
    payoff_ratio: float,
    *,
    fraction: float = 1.0,
) -> KellyResult:
    """Kelly fraction for binary outcomes (win/lose).

    Args:
        win_rate: Probability of winning (0-1).
        payoff_ratio: Average win / average loss (b in Kelly formula).
        fraction: Fractional Kelly multiplier (0-1, default 1.0 = full Kelly).

    Returns:
        KellyResult with optimal sizing.

    Raises:
        ValueError: If inputs are out of valid range.
    """
    if not 0 < win_rate < 1:
        raise ValueError(f"win_rate must be in (0, 1), got {win_rate}")
    if payoff_ratio <= 0:
        raise ValueError(f"payoff_ratio must be > 0, got {payoff_ratio}")
    if not 0 < fraction <= 1:
        raise ValueError(f"fraction must be in (0, 1], got {fraction}")

    p = win_rate
    q = 1 - p
    b = payoff_ratio

    # Kelly formula: f* = (p*b - q) / b
    f_star = (p * b - q) / b
    edge = p * b - q  # Expected value per unit bet

    # Clamp to [0, 1] -- negative Kelly means don't bet
    f_star = max(0.0, min(1.0, f_star))

    return KellyResult(
        full_kelly_fraction=f_star,
        half_kelly_fraction=f_star / 2,
        fractional_kelly=f_star * fraction,
        fraction_used=fraction,
        edge=edge,
        method="binary",
        details={
            "win_rate": win_rate,
            "payoff_ratio": payoff_ratio,
            "p": p,
            "q": q,
            "b": b,
        },
    )


def compute_kelly_general(
    returns: list[float],
    *,
    fraction: float = 1.0,
) -> KellyResult:
    """Kelly fraction for continuous return distribution.

    Uses mean-variance approximation: f* = mu / sigma^2
    where mu = mean return, sigma^2 = variance of returns.

    Args:
        returns: List of per-trade or per-period returns (as fractions, not percentages).
        fraction: Fractional Kelly multiplier.

    Returns:
        KellyResult with optimal sizing.
    """
    if len(returns) < 2:
        raise ValueError(f"Need at least 2 returns, got {len(returns)}")
    if not 0 < fraction <= 1:
        raise ValueError(f"fraction must be in (0, 1], got {fraction}")

    n = len(returns)
    mu = sum(returns) / n
    variance = sum((r - mu) ** 2 for r in returns) / (n - 1)  # Sample variance

    if variance < 1e-12:
        # No variance -- Kelly fraction undefined (infinite edge or no edge)
        f_star = 0.0 if abs(mu) < 1e-12 else 1.0
    else:
        f_star = mu / variance

    # Clamp to [0, 1]
    f_star = max(0.0, min(1.0, f_star))

    edge = mu

    return KellyResult(
        full_kelly_fraction=f_star,
        half_kelly_fraction=f_star / 2,
        fractional_kelly=f_star * fraction,
        fraction_used=fraction,
        edge=edge,
        method="general",
        details={
            "n_returns": n,
            "mean_return": round(mu, 8),
            "variance": round(variance, 8),
            "std_dev": round(math.sqrt(variance), 8),
        },
    )


def compute_kelly_from_trades(
    trade_pnls: list[float],
    starting_equity: float = 100_000.0,
    *,
    fraction: float = 1.0,
    method: str = "auto",
) -> KellyResult:
    """Estimate Kelly fraction from historical trade PnLs.

    Converts absolute PnLs to returns, then applies binary or general Kelly.

    Args:
        trade_pnls: List of trade PnL values (absolute $).
        starting_equity: Starting equity for return calculation.
        fraction: Fractional Kelly multiplier.
        method: "binary" (win/loss only), "general" (full distribution), or "auto".

    Returns:
        KellyResult estimated from trade history.
    """
    if not trade_pnls:
        raise ValueError("trade_pnls must be non-empty")
    if starting_equity <= 0:
        raise ValueError(f"starting_equity must be > 0, got {starting_equity}")

    # Convert to returns
    returns = [pnl / starting_equity for pnl in trade_pnls]

    if method == "auto":
        # Use binary if trade PnLs look like binary outcomes (2 distinct abs values)
        abs_pnls = [abs(p) for p in trade_pnls if p != 0]
        unique_abs = set(round(a, 4) for a in abs_pnls)
        method = "binary" if len(unique_abs) <= 2 else "general"

    if method == "binary":
        wins = [p for p in trade_pnls if p > 0]
        losses = [p for p in trade_pnls if p < 0]
        if not wins or not losses:
            # All wins or all losses -- edge case
            return KellyResult(
                full_kelly_fraction=1.0 if not losses else 0.0,
                half_kelly_fraction=0.5 if not losses else 0.0,
                fractional_kelly=(1.0 if not losses else 0.0) * fraction,
                fraction_used=fraction,
                edge=sum(trade_pnls) / len(trade_pnls) / starting_equity,
                method="binary",
                details={
                    "n_trades": len(trade_pnls),
                    "n_wins": len(wins),
                    "n_losses": len(losses),
                    "all_winners": not losses,
                },
            )
        win_rate = len(wins) / len(trade_pnls)
        avg_win = sum(wins) / len(wins)
        avg_loss = abs(sum(losses) / len(losses))
        payoff_ratio = avg_win / avg_loss if avg_loss > 0 else float("inf")

        result = compute_kelly_binary(win_rate, payoff_ratio, fraction=fraction)
        result.details.update({
            "n_trades": len(trade_pnls),
            "n_wins": len(wins),
            "n_losses": len(losses),
            "avg_win": round(avg_win, 4),
            "avg_loss": round(avg_loss, 4),
        })
        return result

    return compute_kelly_general(returns, fraction=fraction)


def compute_kelly_adjusted_ruin(
    kelly_result: KellyResult,
    n_trades: int = 1000,
    starting_equity: float = 100_000.0,
    ruin_threshold: float = 0.5,
) -> dict[str, Any]:
    """Compute ruin probability at Kelly-optimal sizing.

    Uses the analytic binary ruin formula when available.

    Args:
        kelly_result: Result from a Kelly calculation.
        n_trades: Number of trades to simulate.
        starting_equity: Starting equity.
        ruin_threshold: Fraction of equity that constitutes ruin (0.5 = 50% loss).

    Returns:
        Dict with ruin probability and recommended adjustments.
    """
    details = kelly_result.details
    f = kelly_result.full_kelly_fraction

    result: dict[str, Any] = {
        "kelly_fraction": round(f, 6),
        "n_trades": n_trades,
        "ruin_threshold": ruin_threshold,
    }

    if kelly_result.method == "binary" and "win_rate" in details and "payoff_ratio" in details:
        # Analytic binary ruin probability
        p = details["win_rate"]
        b = details["payoff_ratio"]
        q = 1 - p

        if f > 0 and p > 0 and q > 0:
            # Approximate ruin probability using geometric random walk
            # P(ruin) ~= (q/p)^(equity_multiples) for favorable games
            if p * b > q:  # Positive edge
                ratio = q / (p * b) if p * b > 0 else 1.0
                multiples = math.log(1 / ruin_threshold) / math.log(1 + f * b) if f * b > 0 else float("inf")
                ruin_prob = min(1.0, ratio ** max(1, multiples))
            else:
                ruin_prob = 1.0  # No edge = certain ruin
            result["ruin_probability"] = round(ruin_prob, 6)
            result["half_kelly_ruin"] = round(min(1.0, ruin_prob ** 2), 6)  # Approx: half Kelly squares ruin prob
        else:
            result["ruin_probability"] = 0.0
    else:
        # General case: use normal approximation
        mu = details.get("mean_return", 0)
        sigma = details.get("std_dev", 0)
        if sigma > 0 and f > 0:
            # Drift-diffusion approximation
            drift = f * mu - 0.5 * (f * sigma) ** 2  # Log-growth rate
            vol = f * sigma
            if drift > 0:
                ruin_prob = math.exp(-2 * drift * math.log(1 / ruin_threshold) / (vol ** 2))
                result["ruin_probability"] = round(min(1.0, ruin_prob), 6)
            else:
                result["ruin_probability"] = 1.0
        else:
            result["ruin_probability"] = 0.0

    # Recommend sizing band
    rp = result.get("ruin_probability", 0)
    if rp <= 0.01:
        result["risk_level"] = "low"
        result["recommendation"] = "Full Kelly acceptable"
    elif rp <= 0.05:
        result["risk_level"] = "moderate"
        result["recommendation"] = "Consider half Kelly"
    elif rp <= 0.10:
        result["risk_level"] = "elevated"
        result["recommendation"] = "Use quarter Kelly"
    else:
        result["risk_level"] = "high"
        result["recommendation"] = "Reduce position size significantly"

    return result
