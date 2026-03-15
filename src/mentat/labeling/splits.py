# Train/validation/test split by time. Document ratios and periods for reproducibility.

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Iterator, Optional

import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class TrainValTestSplits:
    """Time-based splits; no look-ahead. Document date/symbol ranges in short doc."""

    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    train_time_range: tuple[int, int]
    val_time_range: tuple[int, int]
    test_time_range: tuple[int, int]


def time_split(
    df: pd.DataFrame,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    timestamp_col: str = "timestamp",
    min_train: int = 100,
    min_val: int = 20,
    min_test: int = 20,
) -> TrainValTestSplits:
    """Split DataFrame by time order (train / val / test). No shuffle; no look-ahead.

    Ratios are applied to the number of rows. If resulting splits are smaller than
    min_* requirements, raises ValueError. Document ratios and periods for Crank.

    Args:
        df: Snapshot DataFrame, sorted by timestamp.
        train_ratio: Fraction of rows for training (default 0.7).
        val_ratio: Fraction for validation (default 0.15).
        test_ratio: Fraction for test (default 0.15).
        timestamp_col: Column used for time ordering and range reporting.
        min_train: Minimum number of rows in train (default 100).
        min_val: Minimum number of rows in val (default 20).
        min_test: Minimum number of rows in test (default 20).

    Returns:
        TrainValTestSplits with train/val/test DataFrames and time ranges.
    """
    if abs(train_ratio + val_ratio + test_ratio - 1.0) > 1e-9:
        raise ValueError("train_ratio + val_ratio + test_ratio must equal 1.0")
    n = len(df)
    if n == 0:
        raise ValueError("DataFrame is empty")
    n_train = int(n * train_ratio)
    n_val = int(n * val_ratio)
    n_test = n - n_train - n_val
    if n_train < min_train or n_val < min_val or n_test < min_test:
        raise ValueError(
            f"Split too small: train={n_train} (min {min_train}), val={n_val} (min {min_val}), test={n_test} (min {min_test})"
        )
    train_df = df.iloc[:n_train]
    val_df = df.iloc[n_train : n_train + n_val]
    test_df = df.iloc[n_train + n_val :]
    ts = timestamp_col
    logger.info("time_split train=%d val=%d test=%d", n_train, n_val, n_test)
    return TrainValTestSplits(
        train=train_df,
        val=val_df,
        test=test_df,
        train_time_range=(int(train_df[ts].min()), int(train_df[ts].max())),
        val_time_range=(int(val_df[ts].min()), int(val_df[ts].max())),
        test_time_range=(int(test_df[ts].min()), int(test_df[ts].max())),
    )


def walk_forward_splits(
    df: pd.DataFrame,
    n_folds: int = 5,
    timestamp_col: str = "timestamp",
    min_train: int = 100,
    min_val: int = 20,
) -> Iterator[tuple[pd.DataFrame, pd.DataFrame, tuple[int, int], tuple[int, int]]]:
    """Yield (train_df, val_df, train_time_range, val_time_range) for each fold (expanding window).

    Aligns with backtest: train on past data, validate on the next period; then expand train
    and validate on the following period. No look-ahead. Use for walk-forward validation
    or to aggregate validation metrics across time.

    Args:
        df: Snapshot DataFrame, sorted by timestamp.
        n_folds: Number of validation folds (default 5).
        timestamp_col: Column for time ordering and range reporting.
        min_train: Minimum rows in the first train set (earlier folds may have more).
        min_val: Minimum rows per validation fold.

    Yields:
        (train_df, val_df, train_time_range, val_time_range) for each fold.
    """
    n = len(df)
    if n < min_train + n_folds * min_val:
        raise ValueError(
            f"Need at least {min_train + n_folds * min_val} rows for {n_folds} folds "
            f"(min_train={min_train}, min_val={min_val}); got {n}"
        )
    # Segment boundaries: n_folds+1 segments; first segment >= min_train, each val segment >= min_val.
    # Simple: first segment size = max(min_train, (n - n_folds * min_val) // 1), then split rest into n_folds.
    first_size = max(min_train, n - n_folds * min_val)
    if first_size > n - min_val:
        raise ValueError("Not enough rows for requested n_folds and min_val")
    rest = n - first_size
    # rest split into n_folds segments (each at least min_val)
    segment_size = rest // n_folds
    if segment_size < min_val:
        raise ValueError(f"Per-fold validation size {segment_size} < min_val {min_val}")
    boundaries = [0, first_size]
    for _ in range(n_folds - 1):
        boundaries.append(boundaries[-1] + segment_size)
    boundaries.append(n)
    ts = timestamp_col
    for i in range(n_folds):
        train_end = boundaries[i + 1]
        val_end = boundaries[i + 2]
        train_df = df.iloc[:train_end]
        val_df = df.iloc[train_end:val_end]
        yield (
            train_df,
            val_df,
            (int(train_df[ts].min()), int(train_df[ts].max())),
            (int(val_df[ts].min()), int(val_df[ts].max())),
        )


def sliding_window_splits(
    df: pd.DataFrame,
    window_size: int,
    step_size: int,
    train_ratio: float = 0.7,
) -> list[TrainValTestSplits]:
    """Generate sliding window splits for walk-forward optimization.

    Unlike walk_forward_splits (anchored), the training window slides forward
    so each window has the same size.

    Args:
        df: DataFrame sorted by time.
        window_size: Total rows per window (train + val).
        step_size: Rows to advance between windows.
        train_ratio: Fraction of window for training.

    Returns:
        List of TrainValTestSplits (val serves as OOS test in walk-forward context).
    """
    n = len(df)
    if window_size > n:
        raise ValueError(f"window_size {window_size} > data length {n}")

    splits = []
    train_size = int(window_size * train_ratio)
    val_size = window_size - train_size

    start = 0
    while start + window_size <= n:
        train_end = start + train_size
        val_end = start + window_size

        train_df = df.iloc[start:train_end].copy()
        val_df = df.iloc[train_end:val_end].copy()

        # Timestamps
        ts_col = "timestamp_ms"
        if ts_col in df.columns:
            t_range = (int(train_df[ts_col].min()), int(train_df[ts_col].max()))
            v_range = (int(val_df[ts_col].min()), int(val_df[ts_col].max()))
        else:
            t_range = (start, train_end)
            v_range = (train_end, val_end)

        splits.append(TrainValTestSplits(
            train=train_df,
            val=val_df,
            test=val_df.copy(),  # OOS = val in walk-forward
            train_time_range=t_range,
            val_time_range=v_range,
            test_time_range=v_range,
        ))

        start += step_size

    return splits
