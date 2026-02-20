# Train a classifier (or regressor); document hyperparameters and data periods for Crank short doc.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.preprocessing import StandardScaler


@dataclass
class TrainResult:
    """Result of training; include in short doc for reproducibility."""

    model: Any  # sklearn classifier
    scaler: Optional[StandardScaler]
    train_accuracy: float
    val_accuracy: float
    train_f1: float
    val_f1: float
    hyperparameters: dict[str, Any]
    train_time_range: tuple[int, int]
    val_time_range: tuple[int, int]
    n_train: int
    n_val: int
    feature_names: list[str]


def train_classifier(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    *,
    scale: bool = True,
    C: float = 1.0,
    max_iter: int = 1000,
    random_state: int = 42,
) -> TrainResult:
    """Train a logistic regression classifier. Document hyperparameters and periods.

    Args:
        X_train: Training features (n_samples, n_features).
        y_train: Training labels (1.0, -1.0, or drop nan before call).
        X_val: Validation features.
        y_val: Validation labels.
        feature_names: Ordered feature names (for short doc and export).
        train_time_range: (min_ts, max_ts) for training data.
        val_time_range: (min_ts, max_ts) for validation data.
        scale: If True, fit StandardScaler on train and transform train/val.
        C: Inverse regularization strength (default 1.0).
        max_iter: Max iterations for solver (default 1000).
        random_state: Random state for reproducibility.

    Returns:
        TrainResult with model, scaler, metrics, and metadata for short doc.
    """
    # Drop nan labels if any
    train_mask = ~np.isnan(y_train)
    val_mask = ~np.isnan(y_val)
    X_t = np.asarray(X_train, dtype=np.float64)
    y_t = np.asarray(y_train, dtype=np.float64)
    X_t = X_t[train_mask]
    y_t = y_t[train_mask]
    X_v = np.asarray(X_val, dtype=np.float64)[val_mask]
    y_v = np.asarray(y_val, dtype=np.float64)[val_mask]

    # Replace nan in features with 0 for sklearn
    np.nan_to_num(X_t, copy=False, nan=0.0)
    np.nan_to_num(X_v, copy=False, nan=0.0)

    scaler = None
    if scale:
        scaler = StandardScaler()
        X_t = scaler.fit_transform(X_t)
        X_v = scaler.transform(X_v)

    clf = LogisticRegression(C=C, max_iter=max_iter, random_state=random_state)
    clf.fit(X_t, y_t)

    y_train_pred = clf.predict(X_t)
    y_val_pred = clf.predict(X_v)
    train_acc = accuracy_score(y_t, y_train_pred)
    val_acc = accuracy_score(y_v, y_val_pred)
    train_f1 = f1_score(y_t, y_train_pred, average="weighted", zero_division=0)
    val_f1 = f1_score(y_v, y_val_pred, average="weighted", zero_division=0)

    return TrainResult(
        model=clf,
        scaler=scaler,
        train_accuracy=train_acc,
        val_accuracy=val_acc,
        train_f1=train_f1,
        val_f1=val_f1,
        hyperparameters={"C": C, "max_iter": max_iter, "scale": scale, "random_state": random_state},
        train_time_range=train_time_range,
        val_time_range=val_time_range,
        n_train=len(y_t),
        n_val=len(y_v),
        feature_names=feature_names,
    )
