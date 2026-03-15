"""Per-strategy attribution: PnL contribution, risk contribution, interaction effects."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def compute_attribution(
    strategy_returns: dict[str, np.ndarray],
    weights: dict[str, float],
) -> dict[str, Any]:
    """Compute detailed attribution across strategies.

    Args:
        strategy_returns: {name: returns_array}
        weights: {name: weight}
    """
    names = list(strategy_returns.keys())
    n = len(names)

    if n == 0:
        return {"error": "No strategies"}

    # Align lengths
    min_len = min(len(v) for v in strategy_returns.values())
    returns = {k: v[:min_len] for k, v in strategy_returns.items()}

    # PnL contribution
    pnl_contrib = {}
    for name in names:
        w = weights.get(name, 1.0 / n)
        pnl_contrib[name] = float(w * np.sum(returns[name]))

    # Risk contribution (marginal)
    risk_contrib = {}
    for name in names:
        w = weights.get(name, 1.0 / n)
        risk_contrib[name] = float(w * np.std(returns[name]))

    # Interaction effects (pairwise correlation contribution)
    interactions = {}
    for i in range(n):
        for j in range(i + 1, n):
            name_i, name_j = names[i], names[j]
            wi = weights.get(name_i, 1.0 / n)
            wj = weights.get(name_j, 1.0 / n)
            corr = np.corrcoef(returns[name_i], returns[name_j])[0, 1]
            if np.isnan(corr):
                corr = 0.0
            interaction = float(2 * wi * wj * corr * np.std(returns[name_i]) * np.std(returns[name_j]))
            interactions[f"{name_i}_x_{name_j}"] = round(interaction, 8)

    # Time-series attribution
    ts_attribution = {}
    for name in names:
        w = weights.get(name, 1.0 / n)
        cumulative = np.cumsum(w * returns[name])
        ts_attribution[name] = cumulative.tolist()

    return {
        "pnl_contribution": pnl_contrib,
        "risk_contribution": risk_contrib,
        "interactions": interactions,
        "time_series_attribution": ts_attribution,
    }
