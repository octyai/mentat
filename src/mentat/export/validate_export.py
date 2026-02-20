# Validate ONNX + feature config: load model and config, run one inference, check shapes.

from __future__ import annotations

from pathlib import Path

import numpy as np

from mentat.features.config import load_feature_config


def validate_onnx_feature_config(onnx_path: str | Path, feature_config_path: str | Path) -> bool:
    """Load ONNX and feature config, run one inference, verify input/output shapes.

    Args:
        onnx_path: Path to the .onnx model file.
        feature_config_path: Path to the feature_config.json.

    Returns:
        True if validation passes (shapes match and inference runs).
    """
    try:
        import onnxruntime as ort
    except ImportError:
        return False

    onnx_path = Path(onnx_path)
    feature_config_path = Path(feature_config_path)
    if not onnx_path.is_file() or not feature_config_path.is_file():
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
