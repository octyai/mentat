# Tests for volatility transition forecast bundle.

import json

import numpy as np
import pandas as pd
import pytest

from mentat.backtest.vol_transition import (
    build_vol_transition_bundle,
    calibrate_and_predict,
    train_transition_model,
)
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


def _make_regime_data(n: int = 500, seed: int = 42):
    """Create synthetic regime sequence + features."""
    rng = np.random.RandomState(seed)
    # 3 regimes cycling with some noise
    regime_ids = np.array([i % 3 for i in range(n)], dtype=float)
    # Add noise to some entries
    for i in range(n):
        if rng.random() < 0.1:
            regime_ids[i] = rng.choice([0, 1, 2])
    features = rng.randn(n, 4)
    feature_names = ["f1", "f2", "f3", "f4"]
    return regime_ids, features, feature_names


def test_train_transition_model() -> None:
    """Model trains and returns expected keys."""
    regime_ids, features, names = _make_regime_data()
    result = train_transition_model(regime_ids, features, names, random_state=42)
    assert "model" in result
    assert "scaler" in result
    assert "classes" in result
    assert len(result["classes"]) >= 2


def test_calibrate_and_predict() -> None:
    """Predictions DataFrame has expected columns."""
    regime_ids, features, names = _make_regime_data()
    model_info = train_transition_model(regime_ids, features, names, random_state=42)
    df, calibration = calibrate_and_predict(model_info, regime_ids, features)
    assert "predicted_regime" in df.columns
    assert "actual_next_regime" in df.columns
    assert "transition_probability" in df.columns
    assert "correct" in df.columns
    assert len(df) > 0


def test_calibration_metrics() -> None:
    """Calibration returns accuracy, brier, ece."""
    regime_ids, features, names = _make_regime_data()
    model_info = train_transition_model(regime_ids, features, names, random_state=42)
    _, calibration = calibrate_and_predict(model_info, regime_ids, features)
    assert "accuracy" in calibration
    assert "brier_score" in calibration
    assert "ece" in calibration
    assert 0.0 <= calibration["accuracy"] <= 1.0


def test_build_bundle_files(tmp_path) -> None:
    """Bundle directory contains expected files."""
    regime_ids, features, names = _make_regime_data()
    bundle_dir = tmp_path / "bundle"
    build_vol_transition_bundle(
        regime_ids, features, names, bundle_dir, random_state=42,
    )
    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "vol_trans_model.json").is_file()
    assert (bundle_dir / "predictions.parquet").is_file()


def test_build_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for vol_transition type."""
    regime_ids, features, names = _make_regime_data()
    bundle_dir = tmp_path / "bundle"
    build_vol_transition_bundle(
        regime_ids, features, names, bundle_dir, random_state=42,
    )
    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.VOL_TRANSITION


def test_build_bundle_model_json(tmp_path) -> None:
    """vol_trans_model.json has expected keys."""
    regime_ids, features, names = _make_regime_data()
    bundle_dir = tmp_path / "bundle"
    build_vol_transition_bundle(
        regime_ids, features, names, bundle_dir, name="test_vt", random_state=42,
    )
    data = json.loads((bundle_dir / "vol_trans_model.json").read_text())
    assert "estimator" in data
    assert "classes" in data
    assert "calibration" in data
    assert "n_train" in data
