# Feature pipeline: snapshot(s) -> feature vector. Formulas match Crank (e.g. order_book.rs).

from __future__ import annotations

import logging
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)

# Ordered feature list; Crank's FeaturePipe must produce the same order.
# Formulas documented so Crank can mirror them (see docs/DATA_CONTRACTS.md).
FEATURE_NAMES = [
    "imbalance",      # (bid_vol - ask_vol) / (bid_vol + ask_vol) at best bid/ask; Crank: OrderBook::imbalance()
    "spread_pct",     # (best_ask - best_bid) / mid * 100
    "bid_depth_5",    # Sum of quantities at best 5 bid levels
    "ask_depth_5",    # Sum of quantities at best 5 ask levels
]
WINDOWED_FEATURE_NAMES = ["imbalance_rolling_mean"]  # Only when window_length > 1.
WINDOW_LENGTH = 1  # Number of snapshots used per feature vector (1 = no history for now).

# Named feature sets (pluggable modules). Each expands to an ordered subset of FEATURE_NAMES + WINDOWED_FEATURE_NAMES.
# "default" = all base + windowed (when window_length > 1). Others are subsets for experimentation.
FEATURE_SETS: dict[str, list[str]] = {
    "default": list(FEATURE_NAMES),  # Expands at resolve time with WINDOWED_FEATURE_NAMES when window_length > 1
    "imbalance": ["imbalance"],
    "spread": ["spread_pct"],
    "depth": ["bid_depth_5", "ask_depth_5"],
    "imbalance_spread": ["imbalance", "spread_pct"],
}


def resolve_feature_names(feature_sets: list[str], window_length: int = 1) -> list[str]:
    """Resolve a list of named feature sets to an ordered list of feature names (no duplicates, first occurrence order).

    Each set name must be in FEATURE_SETS. "default" expands to feature_names(window_length).
    Other sets expand to their predefined subset; only names valid for the current window_length are included.

    Args:
        feature_sets: List of set names, e.g. ["default"] or ["imbalance", "spread"].
        window_length: Used to include windowed features when expanding "default".

    Returns:
        Ordered list of feature names (subset of feature_names(window_length)).
    """
    allowed = set(feature_names(window_length))
    out: list[str] = []
    seen: set[str] = set()
    for name in feature_sets:
        if name not in FEATURE_SETS:
            raise ValueError(f"Unknown feature set {name!r}; allowed: {list(FEATURE_SETS)}")
        if name == "default":
            to_add = feature_names(window_length)
        else:
            to_add = FEATURE_SETS[name]
        for f in to_add:
            if f in allowed and f not in seen:
                out.append(f)
                seen.add(f)
    logger.info("resolved feature names: %s", out)
    return out


def feature_names(window_length: int = 1) -> list[str]:
    """Return the ordered feature names (contract for Crank's FeaturePipe).

    When window_length > 1, includes imbalance_rolling_mean as the last feature.
    """
    names = list(FEATURE_NAMES)
    if window_length > 1:
        names = names + list(WINDOWED_FEATURE_NAMES)
    return names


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


def compute_features(
    row: dict[str, Any],
    window: Optional[list[dict[str, Any]]] = None,
    window_length: int = 1,
) -> np.ndarray:
    """Compute feature vector for one snapshot (and optional history).

    Args:
        row: Single snapshot dict with keys timestamp, bid_prices, bid_qtys, ask_prices, ask_qtys.
        window: Optional list of prior snapshots (current snapshot is last element). Used when
            window_length > 1 to compute rolling features (e.g. imbalance_rolling_mean).
        window_length: Number of snapshots in the window; when > 1, a 5th feature is added.

    Returns:
        One-dimensional float64 array with same length and order as feature_names(window_length).
        Crank's FeaturePipe must produce the same order.
    """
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
    out: list[float] = [imb, spread, bid_d5, ask_d5]
    if window_length > 1 and window and len(window) > 0:
        imbs = np.array([_imbalance(r) for r in window], dtype=np.float64)
        finite = np.isfinite(imbs)
        rolling_mean = float(np.mean(imbs[finite])) if np.any(finite) else (float(imb) if np.isfinite(imb) else 0.0)
        out.append(rolling_mean)
    return np.array(out, dtype=np.float64)


def compute_features_batch(df: "pd.DataFrame", window_length: int = 1) -> np.ndarray:
    """Compute feature matrix for a DataFrame of snapshots (one row per snapshot).

    When window_length > 1, the first (window_length - 1) rows are skipped so each
    output row has a full window; returns shape (len(df) - window_length + 1, n_features).
    Caller must align df with df.iloc[window_length-1:] when using window_length > 1.
    """
    import pandas as pd
    rows = df.to_dict("records")
    n = len(rows)
    if window_length <= 1:
        vectors = [compute_features(r, window_length=1) for r in rows]
        result = np.stack(vectors)
    else:
        # From row index (window_length-1) to n-1 we have a full window.
        vectors = []
        for i in range(window_length - 1, n):
            window = rows[i - window_length + 1 : i + 1]
            vec = compute_features(rows[i], window=window, window_length=window_length)
            vectors.append(vec)
        result = np.stack(vectors)
    logger.info("compute_features_batch output shape=%s window_length=%d", result.shape, window_length)
    return result
