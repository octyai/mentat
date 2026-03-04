# Volatility transition forecast: train transition model, calibrate, predictions bundle.

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def train_transition_model(
    regime_ids: np.ndarray,
    features: np.ndarray,
    feature_names: list[str],
    *,
    estimator: str = "logistic",
    random_state: int = 42,
) -> dict[str, Any]:
    """Train a model to predict next-period regime from current features.

    Creates (current_regime, features) → next_regime classification.

    Returns:
        Dict with model, scaler, classes, and training metadata.
    """
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import StandardScaler

    # Build X: current features, y: next regime
    valid = ~np.isnan(regime_ids[:-1]) & ~np.isnan(regime_ids[1:])
    X = features[:-1][valid]
    y = regime_ids[1:][valid].astype(int)

    if len(y) < 20:
        raise ValueError(f"Not enough valid transitions ({len(y)}) to train model")

    # Add current regime as feature
    current_regime = regime_ids[:-1][valid].astype(float).reshape(-1, 1)
    X = np.hstack([X, current_regime])
    augmented_names = feature_names + ["current_regime"]

    scaler = StandardScaler()
    X = np.nan_to_num(X, nan=0.0)
    X = scaler.fit_transform(X)

    if estimator == "random_forest":
        model = RandomForestClassifier(n_estimators=50, random_state=random_state)
    else:
        model = LogisticRegression(C=1.0, max_iter=500, random_state=random_state)

    model.fit(X, y)

    classes = sorted(int(c) for c in model.classes_)
    logger.info("transition model trained classes=%s n=%d", classes, len(y))

    return {
        "model": model,
        "scaler": scaler,
        "classes": classes,
        "feature_names": augmented_names,
        "n_train": len(y),
        "estimator": estimator,
    }


def calibrate_and_predict(
    model_info: dict[str, Any],
    regime_ids: np.ndarray,
    features: np.ndarray,
    timestamps: np.ndarray | None = None,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Generate predictions and compute calibration metrics.

    Returns:
        (predictions_df, calibration_metrics)
    """
    model = model_info["model"]
    scaler = model_info["scaler"]

    valid = ~np.isnan(regime_ids[:-1]) & ~np.isnan(regime_ids[1:])
    X = features[:-1][valid]
    current_regime = regime_ids[:-1][valid].astype(float).reshape(-1, 1)
    X = np.hstack([X, current_regime])
    X = np.nan_to_num(X, nan=0.0)
    X = scaler.transform(X)

    y_true = regime_ids[1:][valid].astype(int)

    # Predict probabilities
    proba = model.predict_proba(X)
    y_pred = model.predict(X)

    # Get max probability (confidence)
    max_proba = np.max(proba, axis=1)

    # Build predictions DataFrame
    rows: list[dict] = []
    valid_indices = np.where(valid)[0]
    for i, idx in enumerate(valid_indices):
        row: dict[str, Any] = {
            "current_regime": int(regime_ids[idx]),
            "predicted_regime": int(y_pred[i]),
            "actual_next_regime": int(y_true[i]),
            "transition_probability": float(max_proba[i]),
            "correct": bool(y_pred[i] == y_true[i]),
        }
        if timestamps is not None:
            row["timestamp"] = timestamps[idx]
        rows.append(row)

    df = pd.DataFrame(rows)

    # Calibration metrics
    accuracy = float(np.mean(y_pred == y_true))

    # Brier score (multi-class)
    n_classes = len(model_info["classes"])
    brier = 0.0
    for i in range(len(y_true)):
        for j, c in enumerate(model_info["classes"]):
            p = proba[i, j]
            o = 1.0 if y_true[i] == c else 0.0
            brier += (p - o) ** 2
    brier /= len(y_true)

    # ECE (Expected Calibration Error) - 10 bins
    n_bins = 10
    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    for b in range(n_bins):
        mask = (max_proba >= bin_boundaries[b]) & (max_proba < bin_boundaries[b + 1])
        if mask.sum() == 0:
            continue
        avg_conf = float(max_proba[mask].mean())
        avg_acc = float((y_pred[mask] == y_true[mask]).mean())
        ece += mask.sum() * abs(avg_conf - avg_acc)
    ece /= len(y_true)

    calibration = {
        "accuracy": round(accuracy, 4),
        "brier_score": round(brier, 6),
        "ece": round(ece, 6),
        "n_predictions": len(y_true),
    }

    return df, calibration


def build_vol_transition_bundle(
    regime_ids: np.ndarray,
    features: np.ndarray,
    feature_names: list[str],
    output_dir: str | Path,
    *,
    timestamps: np.ndarray | None = None,
    estimator: str = "logistic",
    name: str | None = None,
    artifacts_index_path: Path | None = None,
    random_state: int = 42,
) -> Path:
    """Train vol transition model, calibrate, and write bundle."""
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter

    output_dir = Path(output_dir)

    # Train
    model_info = train_transition_model(
        regime_ids, features, feature_names,
        estimator=estimator, random_state=random_state,
    )

    # Predict + calibrate
    predictions_df, calibration = calibrate_and_predict(
        model_info, regime_ids, features, timestamps=timestamps,
    )

    # Write bundle
    bundle_name = name or "vol_transition"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.VOL_TRANSITION,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    # vol_trans_model.json
    model_meta = {
        "estimator": model_info["estimator"],
        "classes": model_info["classes"],
        "feature_names": model_info["feature_names"],
        "n_train": model_info["n_train"],
        "calibration": calibration,
    }
    writer.add_json("vol_trans_model.json", model_meta)

    # predictions.parquet
    staging = output_dir / "_staging"
    staging.mkdir(parents=True, exist_ok=True)
    pq_path = staging / "predictions.parquet"
    predictions_df.to_parquet(pq_path, index=False)
    writer.add_file(pq_path)

    # Report
    lines = ["# Volatility Transition Forecast Report\n"]
    lines.append("## Model\n")
    lines.append(f"- Estimator: {model_info['estimator']}")
    lines.append(f"- Classes: {model_info['classes']}")
    lines.append(f"- Training samples: {model_info['n_train']}\n")
    lines.append("## Calibration\n")
    for k, v in calibration.items():
        lines.append(f"- {k}: {v}")
    lines.append("")
    writer.write_report("\n".join(lines))

    ds_hash = hashlib.sha256(f"{len(regime_ids)}".encode()).hexdigest()[:16]
    writer.finalize(dataset_hash=ds_hash, seed=random_state)

    import shutil
    shutil.rmtree(staging, ignore_errors=True)

    validate_bundle(output_dir)
    logger.info("vol transition bundle validated name=%s", bundle_name)

    return output_dir
