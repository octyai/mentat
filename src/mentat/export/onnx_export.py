# Export sklearn classifier/regressor to ONNX; document input/output for Crank.

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType

logger = logging.getLogger(__name__)


# Default input name for Crank inference; document in short doc.
DEFAULT_INPUT_NAME = "float_input"
ONNX_OPSET = 14


@dataclass
class ModelDoc:
    """Documentation for Crank: input/output names and shapes, signal mapping."""

    input_name: str
    input_shape: list[int]  # e.g. [1, num_features]
    output_name: str
    output_shape: list[int]  # e.g. [1, 1] or [1, 3]
    signal_mapping: str  # e.g. "score > 0 -> buy, score < 0 -> sell"
    preprocessing: str  # e.g. "StandardScaler; feature order: imbalance, spread_pct, ..."


def export_sklearn_to_onnx(
    model: Any,
    num_features: int,
    path: str | Path,
    *,
    input_name: str = DEFAULT_INPUT_NAME,
    target_opset: int = ONNX_OPSET,
) -> ModelDoc:
    """Export sklearn pipeline or estimator to ONNX. Document for Crank inference.

    Args:
        model: Sklearn model (e.g. LogisticRegression) or Pipeline.
        num_features: Number of input features (for input shape).
        path: Output .onnx file path.
        input_name: Input tensor name (default float_input).
        target_opset: ONNX opset (default 14).

    Returns:
        ModelDoc with input/output names and shapes for the short doc.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    initial_type = [(input_name, FloatTensorType([None, num_features]))]
    onx = convert_sklearn(model, initial_types=initial_type, target_opset=target_opset)
    with open(path, "wb") as f:
        f.write(onx.SerializeToString())
    logger.info("onnx export model_type=%s n_features=%d path=%s", type(model).__name__, num_features, path)

    # Infer output name and shape from the ONNX graph
    out = onx.graph.output[0]
    output_name = out.name
    output_shape = [d.dim_value if d.dim_value else -1 for d in out.type.tensor_type.shape.dim]
    if not output_shape or all(d == -1 for d in output_shape):
        output_shape = [1, 1]  # default for single score

    return ModelDoc(
        input_name=input_name,
        input_shape=[1, num_features],
        output_name=output_name,
        output_shape=output_shape,
        signal_mapping="score > 0 -> buy (1), score < 0 -> sell (-1); document thresholds in short doc",
        preprocessing="Feature order must match feature config; apply same normalization as in training.",
    )
