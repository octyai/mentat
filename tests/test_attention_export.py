from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from mentat.export.attention_export import export_attention_to_onnx


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_model(n_features: int = 2, hidden_dim: int = 4) -> SimpleNamespace:
    rng = np.random.RandomState(0)
    model = SimpleNamespace()
    model.config = SimpleNamespace(hidden_dim=hidden_dim)
    model._W_q = rng.randn(n_features, hidden_dim).astype(np.float32)
    model._W_k = rng.randn(n_features, hidden_dim).astype(np.float32)
    model._W_v = rng.randn(n_features, hidden_dim).astype(np.float32)
    model._W_out = rng.randn(hidden_dim, 2).astype(np.float32)
    model._b_out = np.zeros(2, dtype=np.float32)
    model._scaler_mean = rng.randn(n_features).astype(np.float32)
    model._scaler_std = np.abs(rng.randn(n_features)).astype(np.float32) + 1e-6
    return model


# ---------------------------------------------------------------------------
# File creation
# ---------------------------------------------------------------------------

def test_export_creates_onnx_file(tmp_path):
    model = _make_mock_model()
    out = tmp_path / "attn.onnx"
    result_path = export_attention_to_onnx(
        model,
        feature_names=["f0", "f1"],
        output_path=out,
        model_name="test_attn",
        window_length=3,
    )
    assert Path(result_path).exists()
    assert result_path == str(out)


def test_export_returns_absolute_path_string(tmp_path):
    model = _make_mock_model()
    out = tmp_path / "model.onnx"
    result = export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)
    assert isinstance(result, str)
    assert Path(result).is_absolute()


def test_export_creates_parent_dirs(tmp_path):
    model = _make_mock_model()
    out = tmp_path / "deep" / "nested" / "model.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)
    assert out.exists()


# ---------------------------------------------------------------------------
# ONNX graph validity
# ---------------------------------------------------------------------------

def test_exported_onnx_loads_successfully(tmp_path):
    import onnx

    model = _make_mock_model()
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)

    loaded = onnx.load(str(out))
    assert loaded is not None


def test_exported_onnx_input_name(tmp_path):
    import onnx

    model = _make_mock_model()
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)

    loaded = onnx.load(str(out))
    input_names = [inp.name for inp in loaded.graph.input]
    assert "input" in input_names


def test_exported_onnx_output_name(tmp_path):
    import onnx

    model = _make_mock_model()
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)

    loaded = onnx.load(str(out))
    output_names = [o.name for o in loaded.graph.output]
    assert "probabilities" in output_names


def test_exported_onnx_input_shape(tmp_path):
    import onnx

    n_features = 2
    window_length = 3
    model = _make_mock_model(n_features=n_features)
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=window_length)

    loaded = onnx.load(str(out))
    inp = loaded.graph.input[0]
    shape = inp.type.tensor_type.shape
    # dim[0] is batch (dynamic), dim[1] is window_length * n_features
    flat_dim = shape.dim[1].dim_value
    assert flat_dim == window_length * n_features


def test_exported_onnx_output_shape(tmp_path):
    import onnx

    model = _make_mock_model()
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)

    loaded = onnx.load(str(out))
    outp = loaded.graph.output[0]
    shape = outp.type.tensor_type.shape
    n_classes = shape.dim[1].dim_value
    assert n_classes == 2


def test_exported_onnx_graph_name(tmp_path):
    import onnx

    model = _make_mock_model()
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, model_name="my_graph", window_length=3)

    loaded = onnx.load(str(out))
    assert loaded.graph.name == "my_graph"


# ---------------------------------------------------------------------------
# Initializer content
# ---------------------------------------------------------------------------

def test_all_weight_initializers_present(tmp_path):
    import onnx

    model = _make_mock_model(n_features=2, hidden_dim=4)
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)

    loaded = onnx.load(str(out))
    init_names = {t.name for t in loaded.graph.initializer}
    for name in ("W_q", "W_k", "W_v", "W_out", "b_out", "scaler_mean", "scaler_std"):
        assert name in init_names, f"Missing initializer: {name}"


def test_none_weights_are_omitted_from_initializers(tmp_path):
    import onnx

    model = _make_mock_model()
    model._W_q = None
    out = tmp_path / "attn.onnx"
    export_attention_to_onnx(model, ["f0", "f1"], out, window_length=3)

    loaded = onnx.load(str(out))
    init_names = {t.name for t in loaded.graph.initializer}
    assert "W_q" not in init_names


# ---------------------------------------------------------------------------
# Varying dimensions
# ---------------------------------------------------------------------------

def test_export_with_larger_dimensions(tmp_path):
    import onnx

    n_features = 5
    hidden_dim = 8
    window_length = 6
    model = _make_mock_model(n_features=n_features, hidden_dim=hidden_dim)
    feature_names = [f"feat_{i}" for i in range(n_features)]
    out = tmp_path / "big.onnx"
    export_attention_to_onnx(model, feature_names, out, window_length=window_length)

    loaded = onnx.load(str(out))
    inp = loaded.graph.input[0]
    flat_dim = inp.type.tensor_type.shape.dim[1].dim_value
    assert flat_dim == window_length * n_features


def test_export_with_single_feature(tmp_path):
    import onnx

    model = _make_mock_model(n_features=1, hidden_dim=4)
    out = tmp_path / "single.onnx"
    export_attention_to_onnx(model, ["f0"], out, window_length=4)

    loaded = onnx.load(str(out))
    inp = loaded.graph.input[0]
    flat_dim = inp.type.tensor_type.shape.dim[1].dim_value
    assert flat_dim == 4
