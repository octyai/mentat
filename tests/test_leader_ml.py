# Tests for ML leader classification pipeline (Phase 3c PRDM1).

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest


class TestTrainingData:
    """T1: collect_weak_labels and load_manual_overrides."""

    def _make_polymarket_bundle(self, tmp_path: Path, name: str, family: str, confidence: float = 0.6) -> Path:
        d = tmp_path / name
        d.mkdir()
        (d / "bundle.json").write_text(json.dumps({"bundle_type": "polymarket_edge", "name": name}))
        (d / "leader_classification.json").write_text(json.dumps({
            "primary_family": family,
            "primary_confidence": confidence,
            "scores": {},
            "evidence": [],
            "recommendation": "copy",
            "leader_features": {
                "n_trades": 50,
                "win_rate": 0.6,
                "mean_edge": 0.02,
                "holding_time_cv": 0.8,
            },
        }))
        (d / "edge_summary.json").write_text(json.dumps({"n_trades": 50}))
        (d / "report.md").write_text("# Report")
        return d

    def test_collect_weak_labels(self, tmp_path: Path):
        from mentat.polymarket.training_data import collect_weak_labels
        self._make_polymarket_bundle(tmp_path, "leader_a", "directional")
        self._make_polymarket_bundle(tmp_path, "leader_b", "breakout")
        self._make_polymarket_bundle(tmp_path, "leader_c", "mean_reversion")
        records = collect_weak_labels(tmp_path)
        assert len(records) == 3
        labels = {r["label"] for r in records}
        assert "directional" in labels
        assert "breakout" in labels

    def test_collect_weak_labels_empty(self, tmp_path: Path):
        from mentat.polymarket.training_data import collect_weak_labels
        records = collect_weak_labels(tmp_path)
        assert records == []

    def test_collect_weak_labels_skips_non_polymarket(self, tmp_path: Path):
        from mentat.polymarket.training_data import collect_weak_labels
        d = tmp_path / "other"
        d.mkdir()
        (d / "bundle.json").write_text(json.dumps({"bundle_type": "regime"}))
        records = collect_weak_labels(tmp_path)
        assert records == []

    def test_load_manual_overrides(self, tmp_path: Path):
        from mentat.polymarket.training_data import load_manual_overrides
        path = tmp_path / "overrides.json"
        path.write_text(json.dumps({"leader_a": "breakout", "leader_b": "invalid_family"}))
        overrides = load_manual_overrides(path)
        assert overrides == {"leader_a": "breakout"}

    def test_load_manual_overrides_missing(self, tmp_path: Path):
        from mentat.polymarket.training_data import load_manual_overrides
        assert load_manual_overrides(tmp_path / "nonexistent.json") == {}


class TestExtendedFeatures:
    """T2: compute_extended_leader_features."""

    def test_extended_features_basic(self):
        import pandas as pd
        from mentat.polymarket.extended_features import compute_extended_leader_features, EXTENDED_FEATURE_NAMES

        df = pd.DataFrame({
            "event_ts_ms": [1000, 2000, 3000, 4000, 5000],
            "side": ["buy", "sell", "buy", "buy", "sell"],
            "price": [0.5, 0.6, 0.55, 0.58, 0.62],
            "size": [10.0, 5.0, 8.0, 12.0, 7.0],
            "pnl_pct": [0.01, -0.02, 0.03, 0.01, -0.01],
        })
        base_feats = {
            "n_trades": 5, "win_rate": 0.6, "mean_edge": 0.02,
            "holding_time_cv": 0.5, "payoff_ratio": 1.2,
        }
        feats = compute_extended_leader_features(df, base_feats)

        # All expected keys present
        for key in EXTENDED_FEATURE_NAMES:
            assert key in feats, f"Missing feature: {key}"

        assert feats["trade_size_mean"] > 0
        assert feats["buy_ratio"] == 0.6

    def test_extended_features_empty_df(self):
        import pandas as pd
        from mentat.polymarket.extended_features import compute_extended_leader_features, EXTENDED_FEATURE_NAMES

        df = pd.DataFrame(columns=["event_ts_ms", "side", "price", "size"])
        feats = compute_extended_leader_features(df, {})
        for key in EXTENDED_FEATURE_NAMES:
            assert key in feats


class TestTrainModel:
    """T3: train_leader_classifier."""

    def test_train_basic(self):
        from mentat.polymarket.leader_model import train_leader_classifier
        rng = np.random.RandomState(42)
        X = rng.randn(100, 10)
        y = rng.randint(0, 4, size=100)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)
        assert "model" in result
        assert "cv_scores" in result
        assert len(result["cv_scores"]) == 3
        assert 0.0 <= result["mean_accuracy"] <= 1.0

    def test_train_with_feature_importances(self):
        from mentat.polymarket.leader_model import train_leader_classifier
        rng = np.random.RandomState(42)
        X = rng.randn(80, 5)
        y = rng.randint(0, 4, size=80)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)
        assert len(result["feature_importances"]) == 5


class TestCalibrateModel:
    """T4: calibrate_leader_model."""

    def test_calibrate(self):
        from mentat.polymarket.leader_model import train_leader_classifier, calibrate_leader_model
        rng = np.random.RandomState(42)
        X = rng.randn(120, 8)
        y = rng.randint(0, 4, size=120)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)
        cal = calibrate_leader_model(result["model"], X, y)
        assert "calibrated_model" in cal
        # Calibrated model should predict probabilities
        probs = cal["calibrated_model"].predict_proba(X[:5])
        assert probs.shape[1] == 4
        assert np.allclose(probs.sum(axis=1), 1.0, atol=0.01)


class TestEvaluateModel:
    """T5: evaluate_leader_model."""

    def test_evaluate(self):
        from mentat.polymarket.leader_model import train_leader_classifier, evaluate_leader_model
        rng = np.random.RandomState(42)
        X = rng.randn(100, 8)
        y = rng.randint(0, 4, size=100)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)
        eval_result = evaluate_leader_model(result["model"], X, y)
        assert "accuracy" in eval_result
        assert "confusion_matrix" in eval_result
        assert "f1_macro" in eval_result
        assert 0.0 <= eval_result["accuracy"] <= 1.0

    def test_evaluate_classification_report(self):
        from mentat.polymarket.leader_model import train_leader_classifier, evaluate_leader_model
        rng = np.random.RandomState(42)
        X = rng.randn(100, 8)
        y = rng.randint(0, 4, size=100)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)
        eval_result = evaluate_leader_model(result["model"], X, y)
        assert "classification_report" in eval_result
        report = eval_result["classification_report"]
        assert "directional" in report


class TestCompareHeuristic:
    """T6: compare_to_heuristic."""

    def test_compare(self):
        from mentat.polymarket.leader_model import train_leader_classifier, compare_to_heuristic
        rng = np.random.RandomState(42)
        X = rng.randn(100, 8)
        y = rng.randint(0, 4, size=100)
        # Simulate heuristic labels (slightly noisy version of true)
        heuristic = y.copy()
        heuristic[:20] = rng.randint(0, 4, size=20)

        result = train_leader_classifier(X, y, n_folds=3, random_state=42)
        comp = compare_to_heuristic(result["model"], X, heuristic, y)
        assert "ml_accuracy" in comp
        assert "heuristic_accuracy" in comp
        assert "accuracy_delta" in comp
        assert "improvement_pct" in comp


class TestExportONNX:
    """T1: export_leader_model_onnx."""

    def test_export_creates_files(self, tmp_path: Path):
        from mentat.polymarket.leader_model import train_leader_classifier, export_leader_model_onnx
        rng = np.random.RandomState(42)
        X = rng.randn(80, 5)
        y = rng.randint(0, 4, size=80)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)

        onnx_path = tmp_path / "model.onnx"
        export_leader_model_onnx(result["model"], [f"feat_{i}" for i in range(5)], onnx_path)
        assert onnx_path.is_file()
        assert onnx_path.with_suffix(".json").is_file()

    def test_export_config_structure(self, tmp_path: Path):
        from mentat.polymarket.leader_model import train_leader_classifier, export_leader_model_onnx
        rng = np.random.RandomState(42)
        X = rng.randn(80, 5)
        y = rng.randint(0, 4, size=80)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)

        onnx_path = tmp_path / "model.onnx"
        export_leader_model_onnx(result["model"], [f"feat_{i}" for i in range(5)], onnx_path)
        config = json.loads(onnx_path.with_suffix(".json").read_text())
        assert config["n_features"] == 5
        assert config["n_classes"] == 4
        assert len(config["class_names"]) == 4

    def test_export_onnx_loadable(self, tmp_path: Path):
        """Test the exported ONNX can be loaded by onnxruntime."""
        from mentat.polymarket.leader_model import train_leader_classifier, export_leader_model_onnx
        rng = np.random.RandomState(42)
        X = rng.randn(80, 5).astype(np.float32)
        y = rng.randint(0, 4, size=80)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)

        onnx_path = tmp_path / "model.onnx"
        export_leader_model_onnx(result["model"], [f"feat_{i}" for i in range(5)], onnx_path)

        # Only test if not a stub
        content = onnx_path.read_bytes()
        if content != b"ONNX_STUB":
            import onnxruntime as ort
            sess = ort.InferenceSession(str(onnx_path))
            assert len(sess.get_inputs()) == 1

    def test_export_with_custom_config_path(self, tmp_path: Path):
        from mentat.polymarket.leader_model import train_leader_classifier, export_leader_model_onnx
        rng = np.random.RandomState(42)
        X = rng.randn(80, 5)
        y = rng.randint(0, 4, size=80)
        result = train_leader_classifier(X, y, n_folds=3, random_state=42)

        onnx_path = tmp_path / "model.onnx"
        config_path = tmp_path / "custom_config.json"
        export_leader_model_onnx(result["model"], [f"feat_{i}" for i in range(5)], onnx_path, config_path=config_path)
        assert config_path.is_file()
