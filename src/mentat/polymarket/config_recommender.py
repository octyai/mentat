# Config recommendations for crank-control based on backtest analysis.

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ConfigRecommendation:
    """Recommended parameters for crank-control deployment."""

    drift_tier: float  # max price drift before abort (e.g., 0.02 = 2%)
    min_liquidity: float  # minimum depth in USD
    max_spread: float  # maximum bid-ask spread
    throttle_target: int  # max trades per hour
    daily_deploy_budget: float  # max daily capital at risk in USD
    rationale: dict[str, str]  # per-parameter rationale

    def to_dict(self) -> dict[str, Any]:
        return {
            "drift_tier": self.drift_tier,
            "min_liquidity": self.min_liquidity,
            "max_spread": self.max_spread,
            "throttle_target": self.throttle_target,
            "daily_deploy_budget": self.daily_deploy_budget,
            "rationale": self.rationale,
        }


def recommend_config(
    edge_summary: dict[str, Any],
    classification: dict[str, Any],
    temporal_arb: dict[str, Any],
    account_stats: dict[str, Any],
    starting_equity: float = 100_000.0,
) -> ConfigRecommendation:
    """Generate config recommendations based on analysis results.

    Args:
        edge_summary: Edge statistics from edge_summary().
        classification: Leader classification result.
        temporal_arb: Temporal arb scoring result.
        account_stats: Account statistics.
        starting_equity: Portfolio starting equity for budget sizing.

    Returns:
        ConfigRecommendation with tuned parameters.
    """
    rationale: dict[str, str] = {}

    # ── Drift tier ──
    # Based on mean edge: if edge is large, allow more drift before aborting
    mean_edge = abs(edge_summary.get("mean_edge", 0.01))
    if mean_edge > 0.05:
        drift = 0.03
        rationale["drift_tier"] = f"large mean edge ({mean_edge:.4f}), allow wider drift"
    elif mean_edge > 0.02:
        drift = 0.02
        rationale["drift_tier"] = f"moderate edge ({mean_edge:.4f}), standard drift"
    else:
        drift = 0.01
        rationale["drift_tier"] = f"thin edge ({mean_edge:.4f}), tight drift control"

    # ── Min liquidity ──
    # Based on typical trade size
    n_trades = account_stats.get("n_trades", 0)
    total_volume = account_stats.get("total_volume", 0.0)
    avg_trade_size = total_volume / max(n_trades, 1)

    if avg_trade_size > 1000:
        min_liq = avg_trade_size * 5
        rationale["min_liquidity"] = f"large trades (avg ${avg_trade_size:.0f}), require 5x depth"
    elif avg_trade_size > 100:
        min_liq = avg_trade_size * 3
        rationale["min_liquidity"] = f"medium trades (avg ${avg_trade_size:.0f}), require 3x depth"
    else:
        min_liq = max(avg_trade_size * 2, 50.0)
        rationale["min_liquidity"] = f"small trades (avg ${avg_trade_size:.0f}), require 2x depth"

    # ── Max spread ──
    # Based on edge-to-spread: spread should be < half of mean edge
    if mean_edge > 0.02:
        max_spread = mean_edge * 0.5
        rationale["max_spread"] = f"set to 50% of mean edge ({mean_edge:.4f})"
    else:
        max_spread = 0.01
        rationale["max_spread"] = "thin edge, use conservative 1% max spread"

    # ── Throttle ──
    # Based on inter-trade interval distribution
    span_hours = account_stats.get("span_days", 1) * 24
    trades_per_hour = n_trades / max(span_hours, 1)
    # Allow 2x observed rate, capped
    throttle = max(1, min(int(trades_per_hour * 2 + 0.5), 60))
    rationale["throttle_target"] = f"2x observed rate ({trades_per_hour:.1f}/hr), capped at 60"

    # ── Daily deploy budget ──
    # Based on win rate, payoff ratio, and drawdown risk
    win_rate = account_stats.get("win_rate", 0.5)
    tarb_class = temporal_arb.get("classification", "uncertain")
    family = classification.get("primary_family", "uncertain")

    # Conservative sizing: fraction of equity
    if tarb_class == "robust" and win_rate > 0.55:
        budget_frac = 0.10
        rationale["daily_deploy_budget"] = f"robust + high win rate ({win_rate:.1%}), allocate 10%"
    elif tarb_class == "copyable" and win_rate > 0.5:
        budget_frac = 0.05
        rationale["daily_deploy_budget"] = f"copyable + positive win rate, allocate 5%"
    elif tarb_class == "latency_arb":
        budget_frac = 0.01
        rationale["daily_deploy_budget"] = "latency arb detected, minimal allocation (1%)"
    else:
        budget_frac = 0.03
        rationale["daily_deploy_budget"] = "standard conservative allocation (3%)"

    daily_budget = starting_equity * budget_frac

    rec = ConfigRecommendation(
        drift_tier=round(drift, 4),
        min_liquidity=round(min_liq, 2),
        max_spread=round(max_spread, 4),
        throttle_target=throttle,
        daily_deploy_budget=round(daily_budget, 2),
        rationale=rationale,
    )

    logger.info(
        "config recommendation: drift=%.4f spread=%.4f throttle=%d budget=%.0f",
        drift, max_spread, throttle, daily_budget,
    )
    return rec
