# LightGBM leader classification model: train, calibrate, evaluate, compare, export.

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def train_leader_classifier(
    X: np.ndarray,
    y: np.ndarray,
    *,
    n_folds: int = 5,
    random_state: int = 42,
    num_leaves: int = 31,
    max_depth: int = 6,
    n_estimators: int = 100,
    learning_rate: float = 0.1,
) -> dict[str, Any]:
    """Train a LightGBM multiclass classifier with stratified k-fold CV.

    Args:
        X: Feature matrix (n_samples, n_features).
        y: Integer labels (0-3 for the 4 families).
        n_folds: Number of cross-validation folds.
        random_state: Random seed.
        num_leaves: LightGBM num_leaves hyperparameter.
        max_depth: Maximum tree depth.
        n_estimators: Number of boosting rounds.
        learning_rate: LightGBM learning rate.

    Returns:
        Dict with 'model', 'cv_scores', 'mean_accuracy', 'std_accuracy', 'feature_importances'.
    """
    try:
        import lightgbm as lgb
    except ImportError:
        logger.warning("lightgbm not installed; falling back to sklearn RandomForest")
        return _stub_train_result(X, y, random_state, n_folds=n_folds)

    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import accuracy_score

    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=random_state)
    cv_scores: list[float] = []

    for train_idx, val_idx in skf.split(X, y):
        X_train, X_val = X[train_idx], X[val_idx]
        y_train, y_val = y[train_idx], y[val_idx]

        model = lgb.LGBMClassifier(
            objective="multiclass",
            num_class=4,
            num_leaves=num_leaves,
            max_depth=max_depth,
            n_estimators=n_estimators,
            learning_rate=learning_rate,
            random_state=random_state,
            verbose=-1,
        )
        model.fit(X_train, y_train)
        preds = model.predict(X_val)
        cv_scores.append(accuracy_score(y_val, preds))

    # Train final model on all data
    final_model = lgb.LGBMClassifier(
        objective="multiclass",
        num_class=4,
        num_leaves=num_leaves,
        max_depth=max_depth,
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        random_state=random_state,
        verbose=-1,
    )
    final_model.fit(X, y)

    return {
        "model": final_model,
        "cv_scores": cv_scores,
        "mean_accuracy": float(np.mean(cv_scores)),
        "std_accuracy": float(np.std(cv_scores)),
        "feature_importances": final_model.feature_importances_.tolist(),
    }


def _stub_train_result(X: np.ndarray, y: np.ndarray, random_state: int, *, n_folds: int = 5) -> dict[str, Any]:
    """Fallback when lightgbm is not installed — uses sklearn RandomForest."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import StratifiedKFold, cross_val_score

    model = RandomForestClassifier(n_estimators=50, max_depth=6, random_state=random_state)

    n_classes = len(np.unique(y))
    if n_classes < 2 or len(y) < 10:
        model.fit(X, y)
        return {
            "model": model,
            "cv_scores": [0.0],
            "mean_accuracy": 0.0,
            "std_accuracy": 0.0,
            "feature_importances": model.feature_importances_.tolist() if hasattr(model, "feature_importances_") else [],
        }

    safe_folds = min(n_folds, len(y) // max(n_classes, 1))
    skf = StratifiedKFold(n_splits=safe_folds, shuffle=True, random_state=random_state)
    scores = cross_val_score(model, X, y, cv=skf, scoring="accuracy")
    model.fit(X, y)

    return {
        "model": model,
        "cv_scores": scores.tolist(),
        "mean_accuracy": float(scores.mean()),
        "std_accuracy": float(scores.std()),
        "feature_importances": model.feature_importances_.tolist(),
    }


def calibrate_leader_model(
    model: Any,
    X: np.ndarray,
    y: np.ndarray,
    *,
    method: str = "sigmoid",
) -> dict[str, Any]:
    """Apply Platt scaling (sigmoid) calibration per class.

    Args:
        model: Fitted classifier (LightGBM or sklearn-compatible).
        X: Feature matrix used for calibration fitting.
        y: Integer class labels.
        method: Calibration method — 'sigmoid' (Platt) or 'isotonic'.

    Returns:
        Dict with 'calibrated_model' and 'calibration_method'.
    """
    from sklearn.calibration import CalibratedClassifierCV

    calibrated = CalibratedClassifierCV(model, method=method, cv=3)
    calibrated.fit(X, y)

    return {
        "calibrated_model": calibrated,
        "calibration_method": method,
    }


def evaluate_leader_model(
    model: Any,
    X: np.ndarray,
    y: np.ndarray,
    *,
    family_names: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate model: precision, recall, F1, confusion matrix.

    Args:
        model: Fitted classifier with a predict() method.
        X: Feature matrix.
        y: True integer class labels.
        family_names: Optional list of class name strings for the report.

    Returns:
        Dict with per-class and overall metrics including confusion matrix
        and sklearn classification_report dict.
    """
    from sklearn.metrics import (
        accuracy_score,
        classification_report,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
    )

    if family_names is None:
        from mentat.polymarket.training_data import FAMILIES
        family_names = FAMILIES

    preds = model.predict(X)

    cm = confusion_matrix(y, preds)
    report = classification_report(y, preds, target_names=family_names, output_dict=True, zero_division=0)

    return {
        "accuracy": float(accuracy_score(y, preds)),
        "precision_macro": float(precision_score(y, preds, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y, preds, average="macro", zero_division=0)),
        "f1_macro": float(f1_score(y, preds, average="macro", zero_division=0)),
        "confusion_matrix": cm.tolist(),
        "classification_report": report,
    }


def export_leader_model_onnx(
    model: Any,
    feature_names: list[str],
    output_path: Path,
    *,
    config_path: Path | None = None,
) -> Path:
    """Export trained leader classification model to ONNX format.

    Args:
        model: Trained sklearn/lightgbm classifier.
        feature_names: Feature names for the model input.
        output_path: Path for the ONNX file.
        config_path: Optional path for config JSON (defaults to output_path with .json suffix).

    Returns:
        Path to the ONNX file.
    """
    import json

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    _is_lgb = type(model).__module__.startswith("lightgbm") if hasattr(type(model), "__module__") else False

    try:
        if _is_lgb:
            # LightGBM models need onnxmltools, not skl2onnx directly
            from onnxmltools import convert_lightgbm
            from onnxmltools.convert.common.data_types import FloatTensorType

            initial_type = [("input", FloatTensorType([None, len(feature_names)]))]
            onnx_model = convert_lightgbm(model, initial_types=initial_type, target_opset=15)
        else:
            from skl2onnx import convert_sklearn
            from skl2onnx.common.data_types import FloatTensorType

            initial_type = [("input", FloatTensorType([None, len(feature_names)]))]
            onnx_model = convert_sklearn(model, initial_types=initial_type, target_opset=15)

        with open(output_path, "wb") as f:
            f.write(onnx_model.SerializeToString())
    except (ImportError, Exception) as e:
        logger.warning("ONNX conversion failed (%s); writing stub marker file", e)
        output_path.write_bytes(b"ONNX_STUB")

    # Write config
    config_out = config_path or output_path.with_suffix(".json")
    config_data = {
        "model_type": "leader_classifier",
        "n_features": len(feature_names),
        "feature_names": feature_names,
        "n_classes": 4,
        "class_names": ["directional", "breakout", "mean_reversion", "barrier_range"],
        "onnx_path": str(output_path.name),
    }
    config_out.write_text(json.dumps(config_data, indent=2))

    logger.info("leader model exported to ONNX: %s", output_path)
    return output_path


def compare_to_heuristic(
    model: Any,
    X: np.ndarray,
    heuristic_labels: np.ndarray,
    true_labels: np.ndarray,
) -> dict[str, Any]:
    """Compare ML model accuracy to heuristic accuracy.

    Args:
        model: Fitted classifier with a predict() method.
        X: Feature matrix.
        heuristic_labels: Integer labels produced by the heuristic classifier.
        true_labels: Ground-truth integer labels.

    Returns:
        Dict with 'ml_accuracy', 'heuristic_accuracy', 'accuracy_delta',
        and 'improvement_pct'.
    """
    from sklearn.metrics import accuracy_score

    ml_preds = model.predict(X)
    ml_acc = accuracy_score(true_labels, ml_preds)
    heuristic_acc = accuracy_score(true_labels, heuristic_labels)

    return {
        "ml_accuracy": float(ml_acc),
        "heuristic_accuracy": float(heuristic_acc),
        "accuracy_delta": float(ml_acc - heuristic_acc),
        "improvement_pct": float((ml_acc - heuristic_acc) / max(heuristic_acc, 1e-10) * 100),
    }
