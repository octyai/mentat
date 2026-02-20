#!/usr/bin/env python3
"""Validate ONNX + feature config export: load model and config, run one inference, check shapes.

Usage:
    python examples/validate_export.py --onnx models/model.onnx --feature-config models/feature_config.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root for imports when run as script
if __name__ == "__main__":
    _root = Path(__file__).resolve().parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

from mentat.export.validate_export import get_onnx_opset, validate_onnx_feature_config
from mentat.features.config import load_feature_config


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ONNX + feature config export")
    parser.add_argument("--onnx", type=Path, required=True, help="Path to .onnx model")
    parser.add_argument("--feature-config", type=Path, required=True, help="Path to feature_config.json")
    parser.add_argument("--target-opset", type=int, default=None, help="Require model opset >= this (e.g. 14)")
    args = parser.parse_args()

    if not args.onnx.is_file():
        print(f"ONNX file not found: {args.onnx}")
        return 1
    if not args.feature_config.is_file():
        print(f"Feature config not found: {args.feature_config}")
        return 1
    config = load_feature_config(args.feature_config)
    if not config.get("feature_names"):
        print("Feature config missing 'feature_names'")
        return 1

    try:
        import onnxruntime as ort
    except ImportError:
        print("onnxruntime not installed; pip install onnxruntime")
        return 1

    opset = get_onnx_opset(args.onnx)
    if opset is not None:
        print(f"ONNX opset: {opset}")
    if not validate_onnx_feature_config(args.onnx, args.feature_config, target_opset=args.target_opset):
        print("Validation failed: inference, shape check, or opset check failed.")
        return 1

    session = ort.InferenceSession(str(args.onnx), providers=["CPUExecutionProvider"])
    num_features = len(config["feature_names"])
    input_name = session.get_inputs()[0].name
    output_name = session.get_outputs()[0].name
    import numpy as np
    X = np.zeros((1, num_features), dtype=np.float32)
    out = session.run([output_name], {input_name: X})[0]
    print(f"Input  name={input_name!r} shape=[1, {num_features}]")
    print(f"Output name={output_name!r} shape={list(out.shape)}")
    print("Validation OK: shapes match and inference runs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
