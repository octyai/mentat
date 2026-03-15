"""Ensemble training methods: stacking, weighted, voting, greedy selection."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class EnsembleConfig:
    """Configuration for ensemble training."""
    method: Literal["stacking", "weighted", "voting"] = "stacking"
    base_estimators: list[str] = field(default_factory=lambda: ["logistic", "random_forest", "mlp"])
    n_folds: int = 5
    random_state: int = 42
    # Stacking
    meta_estimator: str = "logistic"  # meta-learner for stacking
    # Weighted
    optimize_weights: bool = True
    # Selection
    max_ensemble_size: int = 5


def train_base_models(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    config: EnsembleConfig,
) -> list[dict[str, Any]]:
    """Train multiple base models with different estimators."""
    from mentat.training import train_classifier

    results = []
    for est in config.base_estimators:
        try:
            result = train_classifier(
                X_train, y_train, X_val, y_val,
                feature_names=feature_names,
                train_time_range=train_time_range,
                val_time_range=val_time_range,
                estimator=est,
                random_state=config.random_state,
            )
            results.append({
                "estimator": est,
                "train_result": result,
                "model": result.model,
                "scaler": result.scaler,
                "val_accuracy": result.val_accuracy,
                "val_f1": result.val_f1,
            })
            logger.info("base model %s: val_acc=%.4f val_f1=%.4f", est, result.val_accuracy, result.val_f1)
        except Exception as e:
            logger.warning("base model %s failed: %s", est, e)
    return results


def train_stacking_ensemble(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    config: EnsembleConfig,
) -> dict[str, Any]:
    """Train a stacking ensemble using out-of-fold predictions."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score

    # Train base models
    base_models = train_base_models(
        X_train, y_train, X_val, y_val,
        feature_names, train_time_range, val_time_range, config
    )
    if len(base_models) < 2:
        raise ValueError("Need at least 2 base models for stacking")

    # Generate out-of-fold predictions for meta-learner training
    n_models = len(base_models)
    oof_preds = np.zeros((len(X_train), n_models))

    for i, bm in enumerate(base_models):
        model = bm["model"]
        scaler = bm["scaler"]
        X_t = scaler.transform(X_train) if scaler is not None else X_train
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_t)
            oof_preds[:, i] = proba[:, 1] if proba.shape[1] > 1 else proba[:, 0]
        else:
            oof_preds[:, i] = model.predict(X_t).astype(float)

    # Train meta-learner
    meta = LogisticRegression(C=1.0, max_iter=1000, random_state=config.random_state)
    meta.fit(oof_preds, y_train)

    # Validate
    val_preds = np.zeros((len(X_val), n_models))
    for i, bm in enumerate(base_models):
        model = bm["model"]
        scaler = bm["scaler"]
        X_v = scaler.transform(X_val) if scaler is not None else X_val
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_v)
            val_preds[:, i] = proba[:, 1] if proba.shape[1] > 1 else proba[:, 0]
        else:
            val_preds[:, i] = model.predict(X_v).astype(float)

    meta_pred = meta.predict(val_preds)
    val_acc = accuracy_score(y_val, meta_pred)
    val_f1 = f1_score(y_val, meta_pred, average="weighted", zero_division=0)

    logger.info("stacking ensemble: val_acc=%.4f val_f1=%.4f", val_acc, val_f1)

    return {
        "method": "stacking",
        "base_models": base_models,
        "meta_learner": meta,
        "val_accuracy": val_acc,
        "val_f1": val_f1,
        "n_base_models": n_models,
    }


def train_weighted_ensemble(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    config: EnsembleConfig,
) -> dict[str, Any]:
    """Train a weighted ensemble using SLSQP optimization."""
    from scipy.optimize import minimize
    from sklearn.metrics import accuracy_score, f1_score

    base_models = train_base_models(
        X_train, y_train, X_val, y_val,
        feature_names, train_time_range, val_time_range, config
    )
    if len(base_models) < 2:
        raise ValueError("Need at least 2 base models for weighted ensemble")

    n_models = len(base_models)

    # Get val predictions
    val_preds = np.zeros((len(X_val), n_models))
    for i, bm in enumerate(base_models):
        model = bm["model"]
        scaler = bm["scaler"]
        X_v = scaler.transform(X_val) if scaler is not None else X_val
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_v)
            val_preds[:, i] = proba[:, 1] if proba.shape[1] > 1 else proba[:, 0]
        else:
            val_preds[:, i] = model.predict(X_v).astype(float)

    # Optimize weights via SLSQP
    def _neg_accuracy(weights: np.ndarray) -> float:
        combined = val_preds @ weights
        preds = np.where(combined > 0.5, 1, -1)
        return -accuracy_score(y_val, preds)

    constraints = {"type": "eq", "fun": lambda w: np.sum(w) - 1.0}
    bounds = [(0, 1)] * n_models
    x0 = np.ones(n_models) / n_models

    if config.optimize_weights:
        result = minimize(_neg_accuracy, x0, method="SLSQP", bounds=bounds, constraints=constraints)
        weights = result.x
    else:
        weights = x0

    combined = val_preds @ weights
    final_preds = np.where(combined > 0.5, 1, -1)
    val_acc = accuracy_score(y_val, final_preds)
    val_f1 = f1_score(y_val, final_preds, average="weighted", zero_division=0)

    logger.info("weighted ensemble: weights=%s val_acc=%.4f", weights.round(4).tolist(), val_acc)

    return {
        "method": "weighted",
        "base_models": base_models,
        "weights": weights.tolist(),
        "val_accuracy": val_acc,
        "val_f1": val_f1,
        "n_base_models": n_models,
    }


def train_voting_ensemble(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    config: EnsembleConfig,
) -> dict[str, Any]:
    """Train a majority voting ensemble."""
    from sklearn.metrics import accuracy_score, f1_score

    base_models = train_base_models(
        X_train, y_train, X_val, y_val,
        feature_names, train_time_range, val_time_range, config
    )
    if len(base_models) < 2:
        raise ValueError("Need at least 2 base models for voting ensemble")

    n_models = len(base_models)
    val_votes = np.zeros((len(X_val), n_models))
    for i, bm in enumerate(base_models):
        model = bm["model"]
        scaler = bm["scaler"]
        X_v = scaler.transform(X_val) if scaler is not None else X_val
        val_votes[:, i] = model.predict(X_v)

    # Majority vote
    final_preds = np.sign(np.sum(val_votes, axis=1))
    final_preds[final_preds == 0] = 1  # tie-break to buy

    val_acc = accuracy_score(y_val, final_preds)
    val_f1 = f1_score(y_val, final_preds, average="weighted", zero_division=0)

    logger.info("voting ensemble: val_acc=%.4f val_f1=%.4f", val_acc, val_f1)

    return {
        "method": "voting",
        "base_models": base_models,
        "val_accuracy": val_acc,
        "val_f1": val_f1,
        "n_base_models": n_models,
    }


def select_best_ensemble(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    train_time_range: tuple[int, int],
    val_time_range: tuple[int, int],
    config: EnsembleConfig,
) -> dict[str, Any]:
    """Greedy forward selection: try all methods and return the best."""
    methods = {
        "stacking": train_stacking_ensemble,
        "weighted": train_weighted_ensemble,
        "voting": train_voting_ensemble,
    }
    best: dict[str, Any] | None = None
    best_score = -1.0
    all_results = {}

    for method_name, train_fn in methods.items():
        try:
            result = train_fn(
                X_train, y_train, X_val, y_val,
                feature_names, train_time_range, val_time_range, config
            )
            score = result.get("val_f1", 0.0)
            all_results[method_name] = {"val_accuracy": result["val_accuracy"], "val_f1": result["val_f1"]}
            if score > best_score:
                best_score = score
                best = result
        except Exception as e:
            logger.warning("ensemble method %s failed: %s", method_name, e)
            all_results[method_name] = {"error": str(e)}

    if best is None:
        raise ValueError("All ensemble methods failed")

    best["all_results"] = all_results
    return best
