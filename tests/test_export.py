# Export tests: ONNX load and run; output shape; feature config and short doc.

import json
import numpy as np
import pytest

from mentat.export import (
    compare_feature_stats,
    compute_feature_stats,
    export_feature_stats,
    export_sklearn_to_onnx,
    ModelDoc,
    write_short_doc,
    validate_onnx_feature_config,
)
from mentat.features import export_feature_config, feature_names


def test_export_sklearn_to_onnx_and_run(tmp_path: pytest.TempPathFactory) -> None:
    from sklearn.linear_model import LogisticRegression
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(20, n_features).astype(np.float32)
    y = np.array([1, -1] * 10)  # binary
    clf.fit(X, y)
    onnx_path = tmp_path / "model.onnx"
    doc = export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    assert onnx_path.is_file()
    assert doc.input_name == "float_input"
    assert doc.input_shape == [1, n_features]

    # Load with onnxruntime and run
    import onnxruntime as rt
    sess = rt.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    out_names = [o.name for o in sess.get_outputs()]
    X_one = np.random.randn(1, n_features).astype(np.float32)
    pred = sess.run(out_names, {inp.name: X_one})[0]
    assert pred.shape[0] == 1
    assert pred.ndim >= 1


def test_write_short_doc_with_version_and_position_sizing(tmp_path: pytest.TempPathFactory) -> None:
    """Short doc can include Version and Position sizing sections."""
    path = tmp_path / "short_doc.md"
    write_short_doc(
        path,
        labeling_rule="Forward return over 1 step.",
        model_version="1.0.0",
        position_sizing="fixed_fraction: 10.0% of equity per trade",
    )
    text = path.read_text()
    assert "## Version" in text
    assert "1.0.0" in text
    assert "## Position sizing" in text
    assert "fixed_fraction" in text


def test_write_short_doc(tmp_path: pytest.TempPathFactory) -> None:
    path = tmp_path / "short_doc.md"
    write_short_doc(
        path,
        labeling_rule="Forward return over 1 step; direction with threshold 0.005",
        train_time_range=(1000, 2000),
        test_time_range=(2001, 3000),
        buy_threshold=0.0,
        sell_threshold=0.0,
        model_doc=ModelDoc(
            input_name="float_input",
            input_shape=[1, 4],
            output_name="label",
            output_shape=[1, 1],
            signal_mapping="score > 0 -> buy",
            preprocessing="StandardScaler; feature order: imbalance, spread_pct, bid_depth_5, ask_depth_5",
        ),
    )
    assert path.is_file()
    content = path.read_text()
    assert "Labeling rule" in content
    assert "Forward return" in content
    assert "float_input" in content
    assert "Train: (1000, 2000)" in content


def test_validate_onnx_feature_config(tmp_path: pytest.TempPathFactory) -> None:
    """validate_onnx_feature_config passes when ONNX and feature config match."""
    from sklearn.linear_model import LogisticRegression
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(20, n_features).astype(np.float32)
    y = np.array([1, -1] * 10)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    feature_config_path = tmp_path / "feature_config.json"
    export_feature_config(feature_config_path)
    assert validate_onnx_feature_config(onnx_path, feature_config_path) is True


def test_validate_onnx_opset(tmp_path: pytest.TempPathFactory) -> None:
    """validate_onnx_feature_config with target_opset passes when model opset >= target."""
    from mentat.export.validate_export import get_onnx_opset, validate_onnx_feature_config
    from sklearn.linear_model import LogisticRegression
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(20, n_features).astype(np.float32)
    y = np.array([1, -1] * 10)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    feature_config_path = tmp_path / "feature_config.json"
    export_feature_config(feature_config_path)
    opset = get_onnx_opset(onnx_path)
    assert opset is not None
    assert validate_onnx_feature_config(onnx_path, feature_config_path, target_opset=opset) is True
    assert validate_onnx_feature_config(onnx_path, feature_config_path, target_opset=99) is False


def test_compute_and_export_feature_stats(tmp_path: pytest.TempPathFactory) -> None:
    """compute_feature_stats and export_feature_stats produce mean, std, quantiles per feature."""
    names = ["a", "b"]
    X = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]], dtype=np.float64)
    stats = compute_feature_stats(X, names)
    assert stats["a"]["mean"] == 3.0
    assert stats["a"]["std"] == pytest.approx(1.632993161855452)
    assert "q25" in stats["a"] and "q50" in stats["a"] and "q75" in stats["a"]
    path = tmp_path / "feature_stats.json"
    export_feature_stats(path, X, names)
    loaded = json.loads(path.read_text())
    assert loaded["b"]["mean"] == 4.0


def test_compare_feature_stats() -> None:
    """compare_feature_stats returns per_feature mean_diff, std_ratio, drift_score and overall_drift_score."""
    baseline = {"a": {"mean": 0.0, "std": 1.0}, "b": {"mean": 2.0, "std": 0.5}}
    current = {"a": {"mean": 0.5, "std": 1.0}, "b": {"mean": 2.0, "std": 0.6}}
    out = compare_feature_stats(baseline, current)
    assert out["features"] == ["a", "b"]
    assert out["per_feature"]["a"]["mean_diff"] == 0.5
    assert out["per_feature"]["a"]["std_ratio"] == 1.0
    assert out["per_feature"]["b"]["mean_diff"] == 0.0
    assert out["per_feature"]["b"]["std_ratio"] == pytest.approx(1.2)
    assert "overall_drift_score" in out
    assert out["overall_drift_score"] >= 0


def test_short_doc_feature_importance(tmp_path: pytest.TempPathFactory) -> None:
    """write_short_doc with feature_importance adds a section."""
    path = tmp_path / "short_doc.md"
    write_short_doc(
        path,
        labeling_rule="Test",
        feature_importance={"imbalance": 0.5, "spread_pct": 0.2},
    )
    content = path.read_text()
    assert "Feature importance" in content
    assert "imbalance" in content
    assert "0.5" in content
