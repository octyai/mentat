# Market depth analysis and liquidity scoring.
#
# Computes liquidity metrics from order book snapshots:
# - Depth imbalance ratio
# - Weighted mid-price
# - Liquidity score (composite)
# - Book pressure index

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class LiquidityScore:
    """Composite liquidity assessment for a market snapshot."""

    score: float  # 0-100 composite score
    grade: str  # "A", "B", "C", "D", "F"
    spread_component: float  # 0-100, tighter = higher
    depth_component: float  # 0-100, deeper = higher
    imbalance_component: float  # 0-100, more balanced = higher
    resilience_component: float  # 0-100, faster recovery = higher


@dataclass
class DepthProfile:
    """Order book depth profile at a point in time."""

    bid_depth_5: float
    ask_depth_5: float
    bid_depth_10: float
    ask_depth_10: float
    depth_imbalance: float  # (bid - ask) / (bid + ask) at top 5
    weighted_mid: float  # Volume-weighted mid price
    book_pressure: float  # Net pressure index


def compute_depth_profile(
    bid_prices: np.ndarray,
    bid_sizes: np.ndarray,
    ask_prices: np.ndarray,
    ask_sizes: np.ndarray,
) -> DepthProfile:
    """Compute depth profile from order book arrays.

    Args:
        bid_prices: Bid prices (descending order, best first).
        bid_sizes: Bid sizes corresponding to bid_prices.
        ask_prices: Ask prices (ascending order, best first).
        ask_sizes: Ask sizes corresponding to ask_prices.

    Returns:
        DepthProfile with depth metrics.
    """
    bid_depth_5 = float(np.sum(bid_sizes[:5]))
    ask_depth_5 = float(np.sum(ask_sizes[:5]))
    bid_depth_10 = float(np.sum(bid_sizes[:10]))
    ask_depth_10 = float(np.sum(ask_sizes[:10]))

    total_5 = bid_depth_5 + ask_depth_5
    depth_imbalance = (bid_depth_5 - ask_depth_5) / total_5 if total_5 > 0 else 0.0

    # Weighted mid-price
    best_bid = float(bid_prices[0]) if len(bid_prices) > 0 else 0.0
    best_ask = float(ask_prices[0]) if len(ask_prices) > 0 else 0.0
    best_bid_size = float(bid_sizes[0]) if len(bid_sizes) > 0 else 0.0
    best_ask_size = float(ask_sizes[0]) if len(ask_sizes) > 0 else 0.0

    total_best = best_bid_size + best_ask_size
    if total_best > 0:
        weighted_mid = (best_bid * best_ask_size + best_ask * best_bid_size) / total_best
    else:
        weighted_mid = (best_bid + best_ask) / 2.0 if (best_bid + best_ask) > 0 else 0.0

    # Book pressure: weighted sum of depth at each level, decaying with distance
    decay = 0.8
    book_pressure = 0.0
    for i in range(min(len(bid_sizes), 10)):
        w = decay ** i
        book_pressure += w * float(bid_sizes[i])
    for i in range(min(len(ask_sizes), 10)):
        w = decay ** i
        book_pressure -= w * float(ask_sizes[i])

    return DepthProfile(
        bid_depth_5=round(bid_depth_5, 4),
        ask_depth_5=round(ask_depth_5, 4),
        bid_depth_10=round(bid_depth_10, 4),
        ask_depth_10=round(ask_depth_10, 4),
        depth_imbalance=round(depth_imbalance, 4),
        weighted_mid=round(weighted_mid, 8),
        book_pressure=round(book_pressure, 4),
    )


def compute_liquidity_score(
    spread_ticks: float,
    bid_depth_5: float,
    ask_depth_5: float,
    *,
    spread_benchmark_ticks: float = 2.0,
    depth_benchmark: float = 10000.0,
    resilience_ratio: float | None = None,
) -> LiquidityScore:
    """Compute a composite liquidity score (0-100).

    Components:
    - Spread: 100 * max(0, 1 - spread/benchmark)
    - Depth: 100 * min(1, avg_depth/benchmark)
    - Imbalance: 100 * (1 - |imbalance|)
    - Resilience: provided externally or defaults to 50

    Args:
        spread_ticks: Current bid-ask spread in ticks (cents).
        bid_depth_5: Total bid depth at top 5 levels.
        ask_depth_5: Total ask depth at top 5 levels.
        spread_benchmark_ticks: Benchmark spread for scoring (lower = more stringent).
        depth_benchmark: Benchmark depth for scoring.
        resilience_ratio: Optional resilience metric (0-1). If None, defaults to 0.5.

    Returns:
        LiquidityScore with composite score and grade.
    """
    # Spread component: tighter is better
    spread_score = max(0.0, 1.0 - spread_ticks / spread_benchmark_ticks) * 100

    # Depth component: deeper is better
    avg_depth = (bid_depth_5 + ask_depth_5) / 2.0
    depth_score = min(1.0, avg_depth / depth_benchmark) * 100

    # Imbalance component: more balanced is better
    total = bid_depth_5 + ask_depth_5
    imbalance = abs(bid_depth_5 - ask_depth_5) / total if total > 0 else 1.0
    imbalance_score = (1.0 - imbalance) * 100

    # Resilience component
    resilience_score = (resilience_ratio if resilience_ratio is not None else 0.5) * 100

    # Composite (weighted average)
    weights = {"spread": 0.30, "depth": 0.30, "imbalance": 0.20, "resilience": 0.20}
    composite = (
        weights["spread"] * spread_score
        + weights["depth"] * depth_score
        + weights["imbalance"] * imbalance_score
        + weights["resilience"] * resilience_score
    )

    # Grade
    if composite >= 80:
        grade = "A"
    elif composite >= 60:
        grade = "B"
    elif composite >= 40:
        grade = "C"
    elif composite >= 20:
        grade = "D"
    else:
        grade = "F"

    return LiquidityScore(
        score=round(composite, 1),
        grade=grade,
        spread_component=round(spread_score, 1),
        depth_component=round(depth_score, 1),
        imbalance_component=round(imbalance_score, 1),
        resilience_component=round(resilience_score, 1),
    )
