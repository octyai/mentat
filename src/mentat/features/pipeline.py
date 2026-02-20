# Feature pipeline: snapshot(s) -> feature vector. Formulas match Crank (e.g. order_book.rs).

from __future__ import annotations

from typing import Any, Optional

import numpy as np

# Ordered feature list; Crank's FeaturePipe must produce the same order.
# Formulas documented so Crank can mirror them (see docs/DATA_CONTRACTS.md).
FEATURE_NAMES = [
    "imbalance",      # (bid_vol - ask_vol) / (bid_vol + ask_vol) at best bid/ask; Crank: OrderBook::imbalance()
    "spread_pct",     # (best_ask - best_bid) / mid * 100
    "bid_depth_5",    # Sum of quantities at best 5 bid levels
    "ask_depth_5",    # Sum of quantities at best 5 ask levels
]
WINDOW_LENGTH = 1  # Number of snapshots used per feature vector (1 = no history for now).


def feature_names() -> list[str]:
    """Return the ordered feature names (contract for Crank's FeaturePipe)."""
    return list(FEATURE_NAMES)


def _best_bid(row: dict[str, Any]) -> tuple[float, float] | None:
    """Best bid (price, qty). Bids are best-first descending in schema."""
    bp = row.get("bid_prices")
    bq = row.get("bid_qtys")
    if bp is None or bq is None or len(bp) == 0 or len(bq) == 0:
        return None
    return (float(bp[0]), float(bq[0]))


def _best_ask(row: dict[str, Any]) -> tuple[float, float] | None:
    """Best ask (price, qty). Asks are best-first ascending in schema."""
    ap = row.get("ask_prices")
    aq = row.get("ask_qtys")
    if ap is None or aq is None or len(ap) == 0 or len(aq) == 0:
        return None
    return (float(ap[0]), float(aq[0]))


def _imbalance(row: dict[str, Any]) -> float:
    """Imbalance at best bid/ask. Matches Crank OrderBook::imbalance(): (b - a) / (b + a)."""
    bid = _best_bid(row)
    ask = _best_ask(row)
    if bid is None or ask is None:
        return float("nan")
    b, a = bid[1], ask[1]
    if b + a == 0.0:
        return float("nan")
    return (b - a) / (b + a)


def _spread_pct(row: dict[str, Any]) -> float:
    """Spread as percentage of mid: (best_ask - best_bid) / mid * 100."""
    bid = _best_bid(row)
    ask = _best_ask(row)
    if bid is None or ask is None:
        return float("nan")
    mid = (bid[0] + ask[0]) / 2.0
    if mid == 0:
        return float("nan")
    return (ask[0] - bid[0]) / mid * 100.0


def _depth_sum(prices: list[float], qtys: list[float], n: int) -> float:
    """Sum of quantities for the best n levels (same order as schema)."""
    if qtys is None or len(qtys) == 0 or n <= 0:
        return 0.0
    return sum(float(q) for q in qtys[:n])


def compute_features(row: dict[str, Any], window: Optional[list[dict[str, Any]]] = None) -> np.ndarray:
    """Compute feature vector for one snapshot (and optional history).

    Args:
        row: Single snapshot dict with keys timestamp, bid_prices, bid_qtys, ask_prices, ask_qtys.
        window: Optional list of prior snapshots (current snapshot can be last element). Not used
            for current feature set (window_length=1).

    Returns:
        One-dimensional float64 array with same length and order as feature_names().
        Crank's FeaturePipe must produce the same order.
    """
    # Currently no windowed features; use only current row.
    imb = _imbalance(row)
    spread = _spread_pct(row)
    def _safe_list(x: Any) -> list:
        return [] if x is None else list(x)
    bid_d5 = _depth_sum(
        _safe_list(row.get("bid_prices")),
        _safe_list(row.get("bid_qtys")),
        5,
    )
    ask_d5 = _depth_sum(
        _safe_list(row.get("ask_prices")),
        _safe_list(row.get("ask_qtys")),
        5,
    )
    return np.array([imb, spread, bid_d5, ask_d5], dtype=np.float64)


def compute_features_batch(df: "pd.DataFrame") -> np.ndarray:
    """Compute feature matrix for a DataFrame of snapshots (one row per snapshot)."""
    import pandas as pd
    rows = df.to_dict("records")
    vectors = [compute_features(r) for r in rows]
    return np.stack(vectors)
