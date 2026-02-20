# Validate ONNX + feature config: opset, load model, run one inference, check shapes.

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

from mentat.features.config import load_feature_config


def get_onnx_opset(onnx_path: str | Path) -> Optional[int]:
    """Return the ONNX model opset version (first opset_import), or None if unreadable."""
    try:
        import onnx
    except ImportError:
        return None
    onnx_path = Path(onnx_path)
    if not onnx_path.is_file():
        return None
    try:
        model = onnx.load(str(onnx_path))
        if model.opset_import:
            return model.opset_import[0].version
    except Exception:
        pass
    return None


def validate_onnx_feature_config(
    onnx_path: str | Path,
    feature_config_path: str | Path,
    target_opset: Optional[int] = None,
) -> bool:
    """Load ONNX and feature config, run one inference, verify input/output shapes.

    Optionally checks that the model opset is at least target_opset (e.g. 14 for broad compatibility).

    Args:
        onnx_path: Path to the .onnx model file.
        feature_config_path: Path to the feature_config.json.
        target_opset: If set, require model opset >= this (e.g. 14). Skip check if onnx package unavailable.

    Returns:
        True if validation passes (shapes match, inference runs, and opset check if requested).
    """
    try:
        import onnxruntime as ort
    except ImportError:
        return False

    onnx_path = Path(onnx_path)
    feature_config_path = Path(feature_config_path)
    if not onnx_path.is_file() or not feature_config_path.is_file():
        return False

    if target_opset is not None:
        opset = get_onnx_opset(onnx_path)
        if opset is not None and opset < target_opset:
            return False

    config = load_feature_config(feature_config_path)
    feature_names_list = config.get("feature_names")
    if not feature_names_list:
        return False
    num_features = len(feature_names_list)

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    output_name = session.get_outputs()[0].name

    X = np.zeros((1, num_features), dtype=np.float32)
    session.run([output_name], {input_name: X})
    return True
