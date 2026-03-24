# Tests for vol transition forecasting API endpoints.

from __future__ import annotations

import importlib
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


def _create_test_bundle(bundle_dir: Path) -> None:
    """Create a minimal VOL_TRANSITION bundle for testing."""
    import pandas as pd

    bundle_dir.mkdir(parents=True, exist_ok=True)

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

    predictions = pd.DataFrame({
        "current_regime": [0, 0, 1, 1, 2, 2],
        "predicted_regime": [0, 1, 1, 2, 2, 0],
        "actual_next_regime": [0, 1, 1, 2, 2, 0],
        "transition_probability": [0.8, 0.6, 0.9, 0.5, 0.7, 0.4],
        "correct": [True, True, True, True, True, True],
    })
    predictions.to_parquet(bundle_dir / "predictions.parquet", index=False)

    bundle_meta = {
        "bundle_type": "vol_transition",
        "name": "test_vol",
        "schema_version": 1,
        "created_at": "2026-03-03T10:00:00Z",
    }
    (bundle_dir / "bundle.json").write_text(json.dumps(bundle_meta))
    (bundle_dir / "report.md").write_text("# Test\n")

    index = [{
        "bundle_type": "vol_transition",
        "name": "test_vol",
        "path": str(bundle_dir),
        "created_at": "2026-03-03T10:00:00Z",
    }]
    (bundle_dir.parent / "index.json").write_text(json.dumps(index))


def _get_app_module():
    """Get the mentat.api.app module (not the FastAPI app object)."""
    import sys
    return sys.modules.get("mentat.api.app") or importlib.import_module("mentat.api.app")


def _reset_vol_singleton():
    """Reset the _get_vol_forecast_service singleton in singletons module."""
    import mentat.api.singletons as _singletons
    fn = getattr(_singletons, "_get_vol_forecast_service", None)
    if fn is not None and hasattr(fn, "_instance"):
        delattr(fn, "_instance")


@pytest.fixture(autouse=True)
def _clean_vol_singleton():
    """Ensure vol forecast singleton is reset before and after each test."""
    _reset_vol_singleton()
    yield
    _reset_vol_singleton()


@pytest.fixture
def client_with_vol_model():
    """Create a test client with a vol transition model loaded."""
    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_dir = Path(tmpdir)
        bundle_dir = artifacts_dir / "test_vol"
        _create_test_bundle(bundle_dir)

        with patch.dict("os.environ", {
            "MENTAT_ARTIFACTS_DIR": str(artifacts_dir),
            "MENTAT_MODELS_DIR": str(artifacts_dir / "models"),
        }):
            _reset_vol_singleton()
            mod = _get_app_module()
            client = TestClient(mod.app)
            yield client


def test_predict_happy_path(client_with_vol_model):
    """Test POST /api/forecasting/vol-transition/predict returns valid response."""
    resp = client_with_vol_model.post(
        "/api/forecasting/vol-transition/predict",
        json={"features": [0.1, 0.02], "current_regime": 0},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "predicted_regime" in data
    assert "transition_probabilities" in data
    probs = data["transition_probabilities"]
    assert abs(sum(probs.values()) - 1.0) < 0.01


def test_calibration_endpoint(client_with_vol_model):
    """Test GET /api/forecasting/vol-transition/calibration."""
    resp = client_with_vol_model.get("/api/forecasting/vol-transition/calibration")
    assert resp.status_code == 200
    data = resp.json()
    assert data["accuracy"] == 0.72
    assert "brier_score" in data


def test_status_endpoint(client_with_vol_model):
    """Test GET /api/forecasting/vol-transition/status."""
    resp = client_with_vol_model.get("/api/forecasting/vol-transition/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("loaded", "not_loaded")


def test_reload_endpoint(client_with_vol_model):
    """Test POST /api/forecasting/vol-transition/reload."""
    resp = client_with_vol_model.post("/api/forecasting/vol-transition/reload")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "loaded"


def test_predict_no_model():
    """Test 503 when no vol transition model available."""
    with tempfile.TemporaryDirectory() as tmpdir:
        with patch.dict("os.environ", {
            "MENTAT_ARTIFACTS_DIR": tmpdir,
            "MENTAT_MODELS_DIR": str(Path(tmpdir) / "models"),
        }):
            _reset_vol_singleton()
            mod = _get_app_module()
            client = TestClient(mod.app)
            resp = client.post(
                "/api/forecasting/vol-transition/predict",
                json={"features": [0.1], "current_regime": 0},
            )
            assert resp.status_code == 503


def test_predict_bad_features(client_with_vol_model):
    """Test 400 when feature count is wrong."""
    resp = client_with_vol_model.post(
        "/api/forecasting/vol-transition/predict",
        json={"features": [0.1, 0.02, 0.5, 0.3, 0.1], "current_regime": 0},
    )
    assert resp.status_code == 400
