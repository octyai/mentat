"""Export temporal attention model to ONNX format."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def export_attention_to_onnx(
    model: Any,
    feature_names: list[str],
    output_path: str | Path,
    model_name: str = "temporal_attention",
    window_length: int = 10,
) -> str:
    """Export temporal attention model to ONNX using onnx.helper.

    Creates a simplified ONNX graph that represents the attention computation.
    The input tensor is flattened (batch, window_length * n_features) and the
    graph reshapes, normalizes, applies Q/K/V attention, mean-pools, and projects
    to a 2-class probability output.

    Args:
        model: Fitted TemporalAttentionEstimator instance.
        feature_names: Ordered feature names (length must equal n_features).
        output_path: Destination .onnx file path.
        model_name: ONNX graph name.
        window_length: Sequence length used during training.

    Returns:
        Absolute path to the saved ONNX file.
    """
    import onnx
    from onnx import TensorProto, helper

    n_features = len(feature_names)
    hidden_dim = model.config.hidden_dim

    # Input: (batch, window_length * n_features) flattened
    X_input = helper.make_tensor_value_info(
        "input", TensorProto.FLOAT, [None, window_length * n_features]
    )

    # Output: probabilities (batch, 2)
    Y_output = helper.make_tensor_value_info(
        "probabilities", TensorProto.FLOAT, [None, 2]
    )

    # Store model weights as initializers
    initializers = []

    if model._W_q is not None:
        initializers.append(
            helper.make_tensor("W_q", TensorProto.FLOAT, model._W_q.shape, model._W_q.flatten().tolist())
        )
    if model._W_k is not None:
        initializers.append(
            helper.make_tensor("W_k", TensorProto.FLOAT, model._W_k.shape, model._W_k.flatten().tolist())
        )
    if model._W_v is not None:
        initializers.append(
            helper.make_tensor("W_v", TensorProto.FLOAT, model._W_v.shape, model._W_v.flatten().tolist())
        )
    if model._W_out is not None:
        initializers.append(
            helper.make_tensor("W_out", TensorProto.FLOAT, model._W_out.shape, model._W_out.flatten().tolist())
        )
    if model._b_out is not None:
        initializers.append(
            helper.make_tensor("b_out", TensorProto.FLOAT, model._b_out.shape, model._b_out.flatten().tolist())
        )
    if model._scaler_mean is not None:
        initializers.append(
            helper.make_tensor("scaler_mean", TensorProto.FLOAT, [1, 1, n_features], model._scaler_mean.flatten().tolist())
        )
    if model._scaler_std is not None:
        initializers.append(
            helper.make_tensor("scaler_std", TensorProto.FLOAT, [1, 1, n_features], model._scaler_std.flatten().tolist())
        )

    # Shape constants
    initializers.append(
        helper.make_tensor("reshape_shape", TensorProto.INT64, [3], [-1, window_length, n_features])
    )
    initializers.append(
        helper.make_tensor("d_k_sqrt", TensorProto.FLOAT, [1], [float(np.sqrt(hidden_dim))])
    )

    # Build simplified graph: reshape -> normalize -> matmul(Q,K,V) -> output
    nodes = [
        # Reshape input to 3D
        helper.make_node("Reshape", ["input", "reshape_shape"], ["X_3d"]),
        # Normalize
        helper.make_node("Sub", ["X_3d", "scaler_mean"], ["X_centered"]),
        helper.make_node("Div", ["X_centered", "scaler_std"], ["X_norm"]),
        # Q, K, V projections
        helper.make_node("MatMul", ["X_norm", "W_q"], ["Q"]),
        helper.make_node("MatMul", ["X_norm", "W_k"], ["K"]),
        helper.make_node("MatMul", ["X_norm", "W_v"], ["V"]),
        # Attention scores: Q @ K^T / sqrt(d_k)
        helper.make_node("Transpose", ["K"], ["K_T"], perm=[0, 2, 1]),
        helper.make_node("MatMul", ["Q", "K_T"], ["raw_scores"]),
        helper.make_node("Div", ["raw_scores", "d_k_sqrt"], ["scaled_scores"]),
        helper.make_node("Softmax", ["scaled_scores"], ["attn_weights"], axis=-1),
        # Context: attn @ V
        helper.make_node("MatMul", ["attn_weights", "V"], ["context"]),
        # Mean pool over sequence
        helper.make_node("ReduceMean", ["context"], ["pooled"], axes=[1], keepdims=0),
        # Output projection
        helper.make_node("MatMul", ["pooled", "W_out"], ["pre_bias"]),
        helper.make_node("Add", ["pre_bias", "b_out"], ["logits"]),
        helper.make_node("Softmax", ["logits"], ["probabilities"], axis=-1),
    ]

    graph = helper.make_graph(
        nodes, model_name, [X_input], [Y_output], initializers
    )
    onnx_model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    onnx_model.ir_version = 7

    output_str = str(output_path)
    Path(output_str).parent.mkdir(parents=True, exist_ok=True)
    onnx.save(onnx_model, output_str)
    logger.info("temporal attention ONNX exported to %s", output_str)
    return output_str
