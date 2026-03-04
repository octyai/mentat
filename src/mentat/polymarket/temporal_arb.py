# Temporal arbitrage scoring: copy survivability as function of imposed latency.

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class TemporalArbResult:
    """Result of temporal arbitrage analysis."""

    delays: list[int]
    ev_curve: list[float]  # expected value at each delay step
    ev_decay_pct: list[float]  # % of original EV remaining
    classification: str  # "latency_arb", "copyable", "robust"
    decay_at_2: float  # fraction of EV lost at delay=2
    decay_at_5: float  # fraction of EV lost at delay=5

    def to_dict(self) -> dict[str, Any]:
        return {
            "delays": self.delays,
            "ev_curve": self.ev_curve,
            "ev_decay_pct": self.ev_decay_pct,
            "classification": self.classification,
            "decay_at_2": self.decay_at_2,
            "decay_at_5": self.decay_at_5,
        }


def copy_survivability_curve(
    trades_df: pd.DataFrame,
    max_delay_steps: int = 10,
) -> tuple[list[int], list[float]]:
    """Compute EV at each delay step by simulating delayed copy execution.

    For each delay d, we shift the "decision" by d positions:
    the copy trade at time t uses the signal from time t-d.
    If the original trade was profitable, delayed execution may lose edge.

    Args:
        trades_df: DataFrame with realized_pnl, price columns.
        max_delay_steps: Maximum delay to test.

    Returns:
        (delays, ev_values) tuple.
    """
    pnls = trades_df["realized_pnl"].values.astype(float)
    n = len(pnls)

    if n < 5:
        return list(range(max_delay_steps + 1)), [0.0] * (max_delay_steps + 1)

    delays = list(range(max_delay_steps + 1))
    ev_values = []

    # Base EV (no delay)
    base_ev = float(pnls.mean())
    ev_values.append(base_ev)

    # For each delay, simulate: copy trader executes d steps later
    # Model: delayed PnL = original PnL * decay factor
    # Decay factor estimated from price changes between trade time and trade+d
    prices = trades_df["price"].values.astype(float) if "price" in trades_df.columns else np.ones(n)

    for d in range(1, max_delay_steps + 1):
        if d >= n:
            ev_values.append(0.0)
            continue

        # Shifted PnL: at position i, use the decision from position i-d
        # but execute at position i's price
        delayed_pnls = np.zeros(n - d)
        for i in range(d, n):
            orig_pnl = pnls[i - d]
            # Price slippage: price moved between original and delayed execution
            price_change = prices[i] - prices[i - d] if i < len(prices) else 0.0
            # If buying: price went up → worse fill; if selling: price went down → worse fill
            side_sign = 1.0 if orig_pnl >= 0 else -1.0
            slippage_impact = abs(price_change) * 0.5  # half of price move as adverse impact
            delayed_pnls[i - d] = orig_pnl - side_sign * slippage_impact * abs(orig_pnl) * 0.1

        ev_values.append(float(delayed_pnls.mean()) if len(delayed_pnls) > 0 else 0.0)

    return delays, ev_values


def temporal_arb_score(
    delays: list[int],
    ev_curve: list[float],
) -> TemporalArbResult:
    """Score the temporal arbitrage profile from a survivability curve.

    Classification:
    - latency_arb: EV collapses >50% by step 2
    - copyable: EV remains >50% through step 5
    - robust: EV remains >80% through step 10

    Args:
        delays: List of delay steps.
        ev_curve: EV at each delay step.

    Returns:
        TemporalArbResult with classification and metrics.
    """
    base_ev = ev_curve[0] if ev_curve else 0.0

    if abs(base_ev) < 1e-10:
        ev_decay_pct = [100.0] * len(delays)
        return TemporalArbResult(
            delays=delays,
            ev_curve=[round(v, 6) for v in ev_curve],
            ev_decay_pct=ev_decay_pct,
            classification="uncertain",
            decay_at_2=1.0,
            decay_at_5=1.0,
        )

    # Compute decay as fraction of original EV remaining
    ev_decay_pct = []
    for ev in ev_curve:
        remaining = ev / base_ev if base_ev != 0 else 0.0
        ev_decay_pct.append(round(max(0.0, remaining) * 100, 2))

    # Decay at specific steps
    decay_at_2 = 1.0 - (ev_decay_pct[2] / 100 if len(ev_decay_pct) > 2 else 0.0)
    decay_at_5 = 1.0 - (ev_decay_pct[5] / 100 if len(ev_decay_pct) > 5 else 0.0)

    # Classification
    if decay_at_2 > 0.5:
        classification = "latency_arb"
    elif len(ev_decay_pct) > 5 and ev_decay_pct[5] >= 50:
        classification = "copyable"
    elif len(ev_decay_pct) > 10 and ev_decay_pct[min(10, len(ev_decay_pct) - 1)] >= 80:
        classification = "robust"
    elif len(ev_decay_pct) > 5 and ev_decay_pct[5] >= 50:
        classification = "copyable"
    else:
        classification = "copyable"  # default: if EV doesn't collapse fast

    result = TemporalArbResult(
        delays=delays,
        ev_curve=[round(v, 6) for v in ev_curve],
        ev_decay_pct=ev_decay_pct,
        classification=classification,
        decay_at_2=round(decay_at_2, 4),
        decay_at_5=round(decay_at_5, 4),
    )

    logger.info(
        "temporal arb: classification=%s decay_at_2=%.1f%% decay_at_5=%.1f%%",
        classification, decay_at_2 * 100, decay_at_5 * 100,
    )
    return result
