# Train a classifier or regressor; document hyperparameters and data periods for Crank short doc.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler


@dataclass
class TrainResult:
    """Result of training; include in short doc for reproducibility."""

    model: Any  # sklearn classifier or regressor
    scaler: Optional[StandardScaler]
    model_type: Literal["classifier", "regressor"] = "classifier"
    # Classifier metrics (when model_type == "classifier")
    train_accuracy: float = 0.0
    val_accuracy: float = 0.0
    train_f1: float = 0.0
    val_f1: float = 0.0
    # Regressor metrics (when model_type == "regressor")
    val_mse: Optional[float] = None
    val_mae: Optional[float] = None
    val_r2: Optional[float] = None
    hyperparameters: dict[str, Any] = field(default_factory=dict)
    train_time_range: tuple[int, int] = (0, 0)
    val_time_range: tuple[int, int] = (0, 0)
    n_train: int = 0
    n_val: int = 0
    feature_names: list[str] = field(default_factory=list)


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
        model_type="classifier",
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


def train_regressor(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    *,
    scale: bool = True,
    alpha: float = 1.0,
    random_state: Optional[int] = None,
) -> TrainResult:
    """Train a Ridge regressor (e.g. predict forward return). Output is continuous score for Crank.

    Args:
        X_train: Training features (n_samples, n_features).
        y_train: Continuous target (e.g. forward return).
        X_val: Validation features.
        y_val: Validation target.
        feature_names: Ordered feature names (for short doc and export).
        train_time_range: (min_ts, max_ts) for training data.
        val_time_range: (min_ts, max_ts) for validation data.
        scale: If True, fit StandardScaler on train and transform train/val.
        alpha: Ridge L2 regularization (default 1.0).
        random_state: Optional random state for reproducibility.

    Returns:
        TrainResult with model_type=\"regressor\", val_mse/val_mae/val_r2 set; accuracy/f1 are 0.
    """
    train_mask = ~np.isnan(y_train)
    val_mask = ~np.isnan(y_val)
    X_t = np.asarray(X_train, dtype=np.float64)[train_mask]
    y_t = np.asarray(y_train, dtype=np.float64)[train_mask]
    X_v = np.asarray(X_val, dtype=np.float64)[val_mask]
    y_v = np.asarray(y_val, dtype=np.float64)[val_mask]
    np.nan_to_num(X_t, copy=False, nan=0.0)
    np.nan_to_num(X_v, copy=False, nan=0.0)

    scaler = None
    if scale:
        scaler = StandardScaler()
        X_t = scaler.fit_transform(X_t)
        X_v = scaler.transform(X_v)

    reg = Ridge(alpha=alpha, random_state=random_state)
    reg.fit(X_t, y_t)

    y_val_pred = reg.predict(X_v)
    val_mse = float(mean_squared_error(y_v, y_val_pred))
    val_mae = float(mean_absolute_error(y_v, y_val_pred))
    val_r2 = float(r2_score(y_v, y_val_pred))

    return TrainResult(
        model=reg,
        scaler=scaler,
        model_type="regressor",
        val_mse=val_mse,
        val_mae=val_mae,
        val_r2=val_r2,
        hyperparameters={"alpha": alpha, "scale": scale, "random_state": random_state},
        train_time_range=train_time_range,
        val_time_range=val_time_range,
        n_train=len(y_t),
        n_val=len(y_v),
        feature_names=feature_names,
    )
