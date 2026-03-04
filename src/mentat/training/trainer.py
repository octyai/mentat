# Train a classifier or regressor; document hyperparameters and data periods for Crank short doc.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge

logger = logging.getLogger(__name__)
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, mean_squared_error, r2_score, roc_auc_score, roc_curve
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor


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
    val_roc_auc: Optional[float] = None
    val_roc_curve: Optional[dict[str, list[float]]] = None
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


# Estimator types: classifier uses logistic | random_forest | mlp; regressor uses ridge | random_forest | mlp.
ClassifierEstimator = Literal["logistic", "random_forest", "mlp"]
RegressorEstimator = Literal["ridge", "random_forest", "mlp"]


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
    estimator: ClassifierEstimator = "logistic",
    n_estimators: int = 100,
    max_depth: Optional[int] = None,
    hidden_layer_sizes: tuple[int, ...] = (64, 32),
    mlp_max_iter: int = 200,
) -> TrainResult:
    """Train a classifier (logistic, random_forest, or mlp). Document hyperparameters and periods.

    Args:
        X_train: Training features (n_samples, n_features).
        y_train: Training labels (1.0, -1.0, or drop nan before call).
        X_val: Validation features.
        y_val: Validation labels.
        feature_names: Ordered feature names (for short doc and export).
        train_time_range: (min_ts, max_ts) for training data.
        val_time_range: (min_ts, max_ts) for validation data.
        scale: If True, fit StandardScaler on train and transform train/val.
        C: Inverse regularization strength for logistic (default 1.0).
        max_iter: Max iterations for logistic solver (default 1000).
        random_state: Random state for reproducibility.
        estimator: "logistic" (default), "random_forest", or "mlp".
        n_estimators: Number of trees for random_forest (default 100).
        max_depth: Max tree depth for random_forest (None = no limit).
        hidden_layer_sizes: Hidden layer sizes for mlp (default (64, 32)).
        mlp_max_iter: Max iterations for mlp (default 200).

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

    if estimator == "logistic":
        clf = LogisticRegression(C=C, max_iter=max_iter, random_state=random_state)
        hyperparams: dict[str, Any] = {"C": C, "max_iter": max_iter, "scale": scale, "random_state": random_state}
    elif estimator == "random_forest":
        clf = RandomForestClassifier(n_estimators=n_estimators, max_depth=max_depth, random_state=random_state)
        hyperparams = {"n_estimators": n_estimators, "max_depth": max_depth, "scale": scale, "random_state": random_state}
    elif estimator == "mlp":
        clf = MLPClassifier(
            hidden_layer_sizes=hidden_layer_sizes,
            max_iter=mlp_max_iter,
            random_state=random_state,
        )
        hyperparams = {"hidden_layer_sizes": list(hidden_layer_sizes), "max_iter": mlp_max_iter, "scale": scale, "random_state": random_state}
    else:
        raise ValueError(f"Unknown classifier estimator {estimator!r}; use logistic, random_forest, or mlp")

    logger.info("train_classifier estimator=%s n_train=%d n_val=%d", estimator, len(y_t), len(y_v))
    clf.fit(X_t, y_t)

    y_train_pred = clf.predict(X_t)
    y_val_pred = clf.predict(X_v)
    train_acc = accuracy_score(y_t, y_train_pred)
    val_acc = accuracy_score(y_v, y_val_pred)
    train_f1 = f1_score(y_t, y_train_pred, average="weighted", zero_division=0)
    val_f1 = f1_score(y_v, y_val_pred, average="weighted", zero_division=0)
    val_roc_auc: Optional[float] = None
    val_roc_curve: Optional[dict[str, list[float]]] = None
    try:
        y_true = (y_v == 1).astype(int)
        scores: np.ndarray
        if hasattr(clf, "predict_proba"):
            probs = clf.predict_proba(X_v)
            classes = list(getattr(clf, "classes_", []))
            idx = classes.index(1.0) if 1.0 in classes else classes.index(1) if 1 in classes else -1
            if idx >= 0:
                scores = probs[:, idx]
            else:
                scores = probs[:, -1]
        elif hasattr(clf, "decision_function"):
            scores = np.asarray(clf.decision_function(X_v), dtype=np.float64)
        else:
            scores = np.asarray(y_val_pred, dtype=np.float64)
        if np.unique(y_true).size >= 2:
            val_roc_auc = float(roc_auc_score(y_true, scores))
            fpr, tpr, thresholds = roc_curve(y_true, scores)
            # Keep payload bounded; dense curves are unnecessary for dashboard comparison.
            if len(fpr) > 200:
                idxs = np.linspace(0, len(fpr) - 1, num=200, dtype=int)
                fpr = fpr[idxs]
                tpr = tpr[idxs]
                thresholds = thresholds[idxs]
            val_roc_curve = {
                "fpr": [float(x) for x in fpr],
                "tpr": [float(x) for x in tpr],
                "thresholds": [float(x) for x in thresholds],
            }
    except (ValueError, AttributeError):
        val_roc_auc = None
        val_roc_curve = None

    logger.info(
        "classifier done accuracy=%.4f f1=%.4f auc=%s",
        val_acc, val_f1, f"{val_roc_auc:.4f}" if val_roc_auc is not None else "n/a",
    )
    return TrainResult(
        model=clf,
        scaler=scaler,
        model_type="classifier",
        train_accuracy=train_acc,
        val_accuracy=val_acc,
        train_f1=train_f1,
        val_f1=val_f1,
        val_roc_auc=val_roc_auc,
        val_roc_curve=val_roc_curve,
        hyperparameters={**hyperparams, "estimator": estimator},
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
    estimator: RegressorEstimator = "ridge",
    n_estimators: int = 100,
    max_depth: Optional[int] = None,
    hidden_layer_sizes: tuple[int, ...] = (64, 32),
    mlp_max_iter: int = 200,
) -> TrainResult:
    """Train a regressor (ridge, random_forest, or mlp). Output is continuous score for Crank.

    Args:
        X_train: Training features (n_samples, n_features).
        y_train: Continuous target (e.g. forward return).
        X_val: Validation features.
        y_val: Validation target.
        feature_names: Ordered feature names (for short doc and export).
        train_time_range: (min_ts, max_ts) for training data.
        val_time_range: (min_ts, max_ts) for validation data.
        scale: If True, fit StandardScaler on train and transform train/val.
        alpha: Ridge L2 regularization when estimator=ridge (default 1.0).
        random_state: Optional random state for reproducibility.
        estimator: "ridge" (default), "random_forest", or "mlp".
        n_estimators: Number of trees for random_forest (default 100).
        max_depth: Max tree depth for random_forest (None = no limit).
        hidden_layer_sizes: Hidden layer sizes for mlp (default (64, 32)).
        mlp_max_iter: Max iterations for mlp (default 200).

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

    if estimator == "ridge":
        reg = Ridge(alpha=alpha, random_state=random_state)
        hyperparams: dict[str, Any] = {"alpha": alpha, "scale": scale, "random_state": random_state}
    elif estimator == "random_forest":
        reg = RandomForestRegressor(n_estimators=n_estimators, max_depth=max_depth, random_state=random_state or 0)
        hyperparams = {"n_estimators": n_estimators, "max_depth": max_depth, "scale": scale, "random_state": random_state}
    elif estimator == "mlp":
        reg = MLPRegressor(
            hidden_layer_sizes=hidden_layer_sizes,
            max_iter=mlp_max_iter,
            random_state=random_state or 0,
        )
        hyperparams = {"hidden_layer_sizes": list(hidden_layer_sizes), "max_iter": mlp_max_iter, "scale": scale, "random_state": random_state}
    else:
        raise ValueError(f"Unknown regressor estimator {estimator!r}; use ridge, random_forest, or mlp")

    logger.info("train_regressor estimator=%s n_train=%d n_val=%d", estimator, len(y_t), len(y_v))
    reg.fit(X_t, y_t)

    y_val_pred = reg.predict(X_v)
    val_mse = float(mean_squared_error(y_v, y_val_pred))
    val_mae = float(mean_absolute_error(y_v, y_val_pred))
    val_r2 = float(r2_score(y_v, y_val_pred))

    logger.info("regressor done r2=%.4f mae=%.6f", val_r2, val_mae)
    return TrainResult(
        model=reg,
        scaler=scaler,
        model_type="regressor",
        val_mse=val_mse,
        val_mae=val_mae,
        val_r2=val_r2,
        hyperparameters={**hyperparams, "estimator": estimator},
        train_time_range=train_time_range,
        val_time_range=val_time_range,
        n_train=len(y_t),
        n_val=len(y_v),
        feature_names=feature_names,
    )
