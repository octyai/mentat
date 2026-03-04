import pandas as pd
import numpy as np
from typing import Tuple

def label_stability(labels: pd.Series, window: int = 10) -> float:
    """Compute the proportion of unchanged labels over a rolling window.
    Returns average stability across the series.
    """
    if len(labels) < window:
        return 1.0
    unchanged = (labels.diff().abs() == 0).astype(int)
    stability = unchanged.rolling(window).mean().mean()
    return float(stability)

def transition_matrix_similarity(mat_a: np.ndarray, mat_b: np.ndarray) -> float:
    """Compute similarity between two transition matrices using Frobenius norm.
    Lower value means more similar.
    """
    if mat_a.shape != mat_b.shape:
        raise ValueError("Matrix shapes must match")
    diff = mat_a - mat_b
    frob = np.linalg.norm(diff, ord='fro')
    # Normalize by size
    return float(frob / np.linalg.norm(mat_a, ord='fro'))

def economic_impact(df: pd.DataFrame, label_col: str = "regime_label", price_col: str = "close", fee_bps: float = 10.0) -> Tuple[float, float]:
    """Simple backtest: go long when label is 1, short when -1, flat otherwise.
    Returns (sharpe, net_pnl).
    """
    positions = df[label_col].replace({0: 0})
    returns = df[price_col].pct_change().fillna(0)
    pnl = positions.shift(1) * returns - fee_bps / 10_000 * np.abs(positions.shift(1))
    net_pnl = pnl.sum()
    if pnl.std() == 0:
        sharpe = 0.0
    else:
        sharpe = pnl.mean() / pnl.std() * np.sqrt(252)
    return float(sharpe), float(net_pnl)
