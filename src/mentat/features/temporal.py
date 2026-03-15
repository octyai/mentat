"""Temporal feature preparation: convert batch features to 3D sequences."""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def prepare_temporal_features(
    df: pd.DataFrame,
    feature_names: list[str],
    window_length: int = 10,
    stride: int = 1,
) -> tuple[np.ndarray, np.ndarray | None, list[int]]:
    """Convert batch feature DataFrame to 3D temporal array.

    Args:
        df: DataFrame with feature columns (and optionally 'label' / 'timestamp_ms').
        feature_names: Ordered feature column names.
        window_length: Number of time steps per sequence.
        stride: Step between consecutive windows.

    Returns:
        X_3d: (n_samples, window_length, n_features)
        y: (n_samples,) labels if 'label' column exists, else None
        indices: Original DataFrame indices for each sample
    """
    if window_length < 1:
        raise ValueError("window_length must be >= 1")

    # Extract feature matrix
    X = df[feature_names].values.astype(np.float64)
    n_rows, n_features = X.shape

    if n_rows < window_length:
        raise ValueError(f"DataFrame has {n_rows} rows but window_length={window_length}")

    # Build sliding windows
    n_samples = (n_rows - window_length) // stride + 1
    X_3d = np.zeros((n_samples, window_length, n_features), dtype=np.float64)
    indices = []

    for i in range(n_samples):
        start = i * stride
        end = start + window_length
        X_3d[i] = X[start:end]
        indices.append(end - 1)  # Label comes from the last row in window

    # Labels from last row in each window
    y = None
    if "label" in df.columns:
        y_raw = df["label"].values
        y = y_raw[indices].astype(np.float64)

    logger.info(
        "temporal features: %d samples, window=%d, stride=%d, features=%d",
        n_samples, window_length, stride, n_features,
    )

    return X_3d, y, indices


def flatten_temporal_features(X_3d: np.ndarray) -> np.ndarray:
    """Flatten 3D temporal features back to 2D for non-temporal models."""
    n_samples, window_length, n_features = X_3d.shape
    return X_3d.reshape(n_samples, window_length * n_features)
