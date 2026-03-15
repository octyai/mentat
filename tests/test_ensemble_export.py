import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from mentat.export.ensemble_export import export_ensemble_bundle

_EXPORT_TARGET = "mentat.export.export_sklearn_to_onnx"


def _make_base_model(name: str, val_acc: float = 0.75, val_f1: float = 0.70):
    return {
        "estimator": name,
        "model": MagicMock(),
        "scaler": MagicMock(),
        "val_accuracy": val_acc,
        "val_f1": val_f1,
    }


def _weighted_result(base_models, weights=None):
    return {
        "method": "weighted",
        "base_models": base_models,
        "weights": weights or [0.5, 0.5],
        "val_accuracy": 0.80,
        "val_f1": 0.78,
    }


def _stacking_result(base_models, meta_learner=None):
    result = {
        "method": "stacking",
        "base_models": base_models,
        "val_accuracy": 0.82,
        "val_f1": 0.80,
    }
    if meta_learner is not None:
        result["meta_learner"] = meta_learner
    return result


# ---------------------------------------------------------------------------
# weighted ensemble
# ---------------------------------------------------------------------------

def test_weighted_ensemble_creates_config_json(tmp_path):
    bms = [_make_base_model("rf"), _make_base_model("lgb")]
    ensemble = _weighted_result(bms, weights=[0.6, 0.4])
    feature_names = ["f0", "f1", "f2"]

    with patch(_EXPORT_TARGET):
        result = export_ensemble_bundle(ensemble, feature_names, tmp_path, model_name="w_test")

    config_path = Path(result["config_file"])
    assert config_path.exists()
    config = json.loads(config_path.read_text())
    assert config["method"] == "weighted"
    assert config["weights"] == [0.6, 0.4]
    assert config["feature_names"] == feature_names
    assert config["n_base_models"] == 2
    assert "meta_learner_onnx" not in config


def test_weighted_ensemble_export_calls_per_base_model(tmp_path):
    bms = [_make_base_model("rf"), _make_base_model("lgb")]
    ensemble = _weighted_result(bms)

    with patch(_EXPORT_TARGET) as mock_export:
        export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    assert mock_export.call_count == 2


def test_weighted_ensemble_result_dict_fields(tmp_path):
    bms = [_make_base_model("svm")]
    ensemble = _weighted_result(bms, weights=[1.0])

    with patch(_EXPORT_TARGET):
        result = export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    assert result["method"] == "weighted"
    assert result["exported_models"] == 1
    assert result["output_dir"] == str(tmp_path)
    assert result["config_file"].endswith("ensemble_config.json")


def test_weighted_ensemble_onnx_filenames_in_config(tmp_path):
    bms = [_make_base_model("rf"), _make_base_model("lgb")]
    ensemble = _weighted_result(bms)

    with patch(_EXPORT_TARGET):
        result = export_ensemble_bundle(ensemble, ["f0", "f1"], tmp_path)

    config = json.loads(Path(result["config_file"]).read_text())
    onnx_files = {m["onnx_file"] for m in config["base_models"]}
    assert "rf_0.onnx" in onnx_files
    assert "lgb_1.onnx" in onnx_files


# ---------------------------------------------------------------------------
# stacking ensemble
# ---------------------------------------------------------------------------

def test_stacking_ensemble_includes_meta_learner_onnx(tmp_path):
    bms = [_make_base_model("rf"), _make_base_model("lgb")]
    meta = MagicMock()
    ensemble = _stacking_result(bms, meta_learner=meta)

    with patch(_EXPORT_TARGET):
        result = export_ensemble_bundle(ensemble, ["f0", "f1"], tmp_path)

    config = json.loads(Path(result["config_file"]).read_text())
    assert config["method"] == "stacking"
    assert config.get("meta_learner_onnx") == "meta_learner.onnx"


def test_stacking_ensemble_meta_learner_feature_names(tmp_path):
    bms = [_make_base_model("rf"), _make_base_model("lgb"), _make_base_model("svm")]
    meta = MagicMock()
    ensemble = _stacking_result(bms, meta_learner=meta)

    with patch(_EXPORT_TARGET) as mock_export:
        export_ensemble_bundle(ensemble, ["f0", "f1"], tmp_path)

    # Last call should be for meta-learner with base_0, base_1, base_2 features
    meta_call = mock_export.call_args_list[-1]
    assert meta_call.kwargs["feature_names"] == ["base_0", "base_1", "base_2"]
    assert meta_call.kwargs["model_name"] == "meta_learner"


def test_stacking_without_meta_learner_key_omits_meta_onnx(tmp_path):
    bms = [_make_base_model("rf")]
    ensemble = _stacking_result(bms, meta_learner=None)

    with patch(_EXPORT_TARGET):
        result = export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    config = json.loads(Path(result["config_file"]).read_text())
    assert "meta_learner_onnx" not in config


# ---------------------------------------------------------------------------
# failing base model is skipped
# ---------------------------------------------------------------------------

def test_failing_base_model_is_skipped(tmp_path, caplog):
    bms = [_make_base_model("rf"), _make_base_model("lgb")]
    ensemble = _weighted_result(bms)

    def _fail_on_rf(model, scaler, feature_names, output_path, model_name):
        if "rf" in model_name:
            raise RuntimeError("ONNX conversion failed")

    with patch(_EXPORT_TARGET, side_effect=_fail_on_rf):
        with caplog.at_level(logging.WARNING):
            result = export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    assert result["exported_models"] == 1
    config = json.loads(Path(result["config_file"]).read_text())
    assert config["n_base_models"] == 1
    assert any("failed to export base model" in r.message for r in caplog.records)


def test_all_base_models_fail_produces_empty_config(tmp_path):
    bms = [_make_base_model("rf"), _make_base_model("lgb")]
    ensemble = _weighted_result(bms)

    with patch(_EXPORT_TARGET, side_effect=RuntimeError("fail")):
        result = export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    assert result["exported_models"] == 0
    config = json.loads(Path(result["config_file"]).read_text())
    assert config["n_base_models"] == 0
    assert config["base_models"] == []


def test_failing_meta_learner_omits_meta_onnx_from_config(tmp_path, caplog):
    bms = [_make_base_model("rf")]
    meta = MagicMock()
    ensemble = _stacking_result(bms, meta_learner=meta)
    call_count = {"n": 0}

    def _fail_on_meta(model, scaler, feature_names, output_path, model_name):
        call_count["n"] += 1
        if model_name == "meta_learner":
            raise RuntimeError("meta fail")

    with patch(_EXPORT_TARGET, side_effect=_fail_on_meta):
        with caplog.at_level(logging.WARNING):
            result = export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    config = json.loads(Path(result["config_file"]).read_text())
    assert "meta_learner_onnx" not in config
    assert any("failed to export meta-learner" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# output directory structure
# ---------------------------------------------------------------------------

def test_output_directory_created_if_not_exists(tmp_path):
    new_dir = tmp_path / "nested" / "bundle"
    bms = [_make_base_model("rf")]
    ensemble = _weighted_result(bms, weights=[1.0])

    with patch(_EXPORT_TARGET):
        export_ensemble_bundle(ensemble, ["f0"], new_dir)

    assert new_dir.is_dir()
    assert (new_dir / "ensemble_config.json").exists()


def test_config_val_accuracy_and_f1_preserved(tmp_path):
    bms = [_make_base_model("rf", val_acc=0.91, val_f1=0.89)]
    ensemble = {
        "method": "weighted",
        "base_models": bms,
        "weights": [1.0],
        "val_accuracy": 0.91,
        "val_f1": 0.89,
    }

    with patch(_EXPORT_TARGET):
        result = export_ensemble_bundle(ensemble, ["f0"], tmp_path)

    config = json.loads(Path(result["config_file"]).read_text())
    assert config["val_accuracy"] == pytest.approx(0.91)
    assert config["val_f1"] == pytest.approx(0.89)
    bm_entry = config["base_models"][0]
    assert bm_entry["val_accuracy"] == pytest.approx(0.91)
    assert bm_entry["val_f1"] == pytest.approx(0.89)
