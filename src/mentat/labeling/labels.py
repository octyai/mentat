# Labeling rule: forward return over N steps. No look-ahead; uses only future from current row.

from __future__ import annotations

from typing import Literal, Optional

import numpy as np
import pandas as pd


def mid_price(row: dict) -> float:
    """Mid price from best bid and best ask. Returns nan if missing."""
    bp = row.get("bid_prices")
    ap = row.get("ask_prices")
    if bp is None or ap is None:
        return float("nan")
    try:
        bp_list = list(bp)
        ap_list = list(ap)
    except (TypeError, ValueError):
        return float("nan")
    if not bp_list or not ap_list:
        return float("nan")
    return (float(bp_list[0]) + float(ap_list[0])) / 2.0


def compute_forward_returns(
    df: pd.DataFrame,
    n_steps: int = 1,
    mid_col: Optional[str] = None,
) -> pd.Series:
    """Compute forward return over next n_steps snapshots (no look-ahead).

    For each row i, uses mid at row i and mid at row i + n_steps. Drops the last
    n_steps rows (no label). Document n_steps in the short doc for Crank.

    Args:
        df: Snapshot DataFrame with bid_prices, ask_prices (or a mid column).
        n_steps: Number of snapshots to look forward (default 1).
        mid_col: If set, use this column as mid price; else compute from bid/ask.

    Returns:
        Series of forward returns (fractional), index aligned with df. Last n_steps are nan.
    """
    if mid_col and mid_col in df.columns:
        mid = df[mid_col]
    else:
        mid = df.apply(mid_price, axis=1)
    fwd = mid.shift(-n_steps) / mid - 1.0
    # Drop last n_steps (no future available)
    fwd.iloc[-n_steps:] = np.nan
    return fwd


def label_direction(
    forward_returns: pd.Series,
    threshold: float = 0.0,
) -> pd.Series:
    """Binary label: 1 if forward return > threshold, 0 if < -threshold, else drop/nan.

    For ternary: 1 = up, -1 = down, 0 = flat. Document threshold in short doc.

    Args:
        forward_returns: Series from compute_forward_returns.
        threshold: Minimum |return| to label as up/down (default 0).

    Returns:
        Series: 1.0 (up), -1.0 (down), or np.nan (flat / no label).
    """
    out = pd.Series(index=forward_returns.index, dtype=float)
    out[:] = np.nan
    out.loc[forward_returns > threshold] = 1.0
    out.loc[forward_returns < -threshold] = -1.0
    return out


def minimum_samples_ok(
    df: pd.DataFrame,
    label_col: str,
    min_per_class: int = 10,
) -> bool:
    """Return True if we have at least min_per_class labeled samples per class (1 and -1)."""
    valid = df[label_col].dropna()
    if len(valid) == 0:
        return False
    up = (valid == 1.0).sum()
    down = (valid == -1.0).sum()
    return up >= min_per_class and down >= min_per_class
