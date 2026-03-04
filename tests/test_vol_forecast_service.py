# Tests for VolTransitionService: model loading, prediction, calibration, status.

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
import pytest


def _create_test_bundle(bundle_dir: Path) -> None:
    """Create a minimal VOL_TRANSITION bundle for testing."""
    import pandas as pd

    bundle_dir.mkdir(parents=True, exist_ok=True)

    # vol_trans_model.json
    model_meta = {
        "estimator": "logistic",
        "classes": [0, 1, 2],
        "feature_names": ["imbalance", "spread_pct", "current_regime"],
        "n_train": 100,
        "calibration": {
            "accuracy": 0.72,
            "brier_score": 0.18,
            "ece": 0.04,
            "n_predictions": 100,
        },
    }
    (bundle_dir / "vol_trans_model.json").write_text(json.dumps(model_meta))

    # predictions.parquet
    predictions = pd.DataFrame({
        "current_regime": [0, 0, 0, 1, 1, 1, 2, 2, 2, 0],
        "predicted_regime": [0, 1, 0, 1, 2, 1, 2, 0, 2, 1],
        "actual_next_regime": [0, 1, 0, 1, 2, 1, 2, 0, 2, 1],
        "transition_probability": [0.8, 0.6, 0.7, 0.9, 0.5, 0.8, 0.7, 0.4, 0.6, 0.5],
        "correct": [True, True, True, True, True, True, True, True, True, True],
    })
    predictions.to_parquet(bundle_dir / "predictions.parquet", index=False)

    # bundle.json
    bundle_meta = {
        "bundle_type": "vol_transition",
        "name": "test_vol_transition",
        "schema_version": 1,
        "created_at": "2026-03-03T10:00:00Z",
    }
    (bundle_dir / "bundle.json").write_text(json.dumps(bundle_meta))

    # report.md
    (bundle_dir / "report.md").write_text("# Test Report\n")

    # index.json (at artifacts level)
    index = [
        {
            "bundle_type": "vol_transition",
            "name": "test_vol_transition",
            "path": str(bundle_dir),
            "created_at": "2026-03-03T10:00:00Z",
        }
    ]
    (bundle_dir.parent / "index.json").write_text(json.dumps(index))


def test_load_model_from_bundle():
    """Test that VolTransitionService loads model from a valid bundle."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        svc = VolTransitionService(artifacts_dir, ttl_seconds=3600)
        assert not svc.loaded
        assert svc.load_model()
        assert svc.loaded


def test_predict_returns_valid_probabilities():
    """Test that predict returns probabilities summing to ~1."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        svc = VolTransitionService(artifacts_dir)
        svc.load_model()

        result = svc.predict([0.1, 0.02], current_regime=0)
        assert "predicted_regime" in result
        assert "transition_probabilities" in result
        probs = result["transition_probabilities"]
        total = sum(probs.values())
        assert abs(total - 1.0) < 0.01, f"Probabilities sum to {total}, expected ~1.0"


def test_calibration_returns_metrics():
    """Test that calibration returns stored metrics."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        svc = VolTransitionService(artifacts_dir)
        svc.load_model()

        cal = svc.calibration()
        assert cal["accuracy"] == 0.72
        assert cal["brier_score"] == 0.18
        assert cal["ece"] == 0.04
        assert cal["n_predictions"] == 100


def test_status_not_loaded():
    """Test status when no model is loaded."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        svc = VolTransitionService(tmpdir)
        status = svc.status()
        assert status["status"] == "not_loaded"
        assert status["stale"] is True


def test_status_loaded():
    """Test status after model is loaded."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        svc = VolTransitionService(artifacts_dir)
        svc.load_model()
        status = svc.status()
        assert status["status"] == "loaded"
        assert status["model_name"] == "logistic"


def test_predict_no_model_raises():
    """Test that predict raises RuntimeError when no model loaded."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        svc = VolTransitionService(tmpdir)
        with pytest.raises(RuntimeError, match="No vol transition model loaded"):
            svc.predict([0.1, 0.02], current_regime=0)


def test_predict_wrong_feature_count():
    """Test that predict raises ValueError for wrong feature count."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        svc = VolTransitionService(artifacts_dir)
        svc.load_model()

        # Model expects 2 features (imbalance, spread_pct); current_regime added internally
        with pytest.raises(ValueError, match="Expected 2 features"):
            svc.predict([0.1, 0.02, 0.5, 0.3], current_regime=0)


def test_reload_model():
    """Test that reload refreshes the model."""
    from mentat.forecasting.vol_transition_service import VolTransitionService

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        svc = VolTransitionService(artifacts_dir, ttl_seconds=1)
        svc.load_model()
        assert svc.loaded

        # Force reload
        svc.load_model()
        assert svc.loaded
