"""Export ensemble models as ONNX bundle with per-model ONNX + meta-learner + config."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def export_ensemble_bundle(
    ensemble_result: dict[str, Any],
    feature_names: list[str],
    output_dir: str | Path,
    model_name: str = "ensemble",
) -> dict[str, Any]:
    """Export ensemble as a bundle directory.

    Creates:
    - Per base model: {estimator}.onnx
    - Meta-learner ONNX (if stacking)
    - ensemble_config.json with method, weights, model list
    """
    from mentat.export import export_sklearn_to_onnx

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    method = ensemble_result["method"]
    base_models = ensemble_result["base_models"]
    exported_models = []

    # Export each base model
    for i, bm in enumerate(base_models):
        est_name = bm["estimator"]
        model = bm["model"]
        scaler = bm["scaler"]
        onnx_name = f"{est_name}_{i}"
        try:
            onnx_path = output_path / f"{onnx_name}.onnx"
            export_sklearn_to_onnx(
                model,
                scaler,
                feature_names=feature_names,
                output_path=str(onnx_path),
                model_name=onnx_name,
            )
            exported_models.append({
                "index": i,
                "estimator": est_name,
                "onnx_file": f"{onnx_name}.onnx",
                "val_accuracy": bm.get("val_accuracy", 0),
                "val_f1": bm.get("val_f1", 0),
            })
        except Exception as e:
            logger.warning("failed to export base model %s: %s", est_name, e)

    # Export meta-learner for stacking
    meta_onnx_file = None
    if method == "stacking" and "meta_learner" in ensemble_result:
        try:
            meta = ensemble_result["meta_learner"]
            meta_path = output_path / "meta_learner.onnx"
            # Meta-learner takes N base model outputs as features
            meta_feature_names = [f"base_{i}" for i in range(len(base_models))]
            export_sklearn_to_onnx(
                meta,
                None,
                feature_names=meta_feature_names,
                output_path=str(meta_path),
                model_name="meta_learner",
            )
            meta_onnx_file = "meta_learner.onnx"
        except Exception as e:
            logger.warning("failed to export meta-learner: %s", e)

    # Write ensemble config
    config = {
        "method": method,
        "n_base_models": len(exported_models),
        "base_models": exported_models,
        "feature_names": feature_names,
        "val_accuracy": ensemble_result.get("val_accuracy", 0),
        "val_f1": ensemble_result.get("val_f1", 0),
    }
    if method == "stacking" and meta_onnx_file:
        config["meta_learner_onnx"] = meta_onnx_file
    if method == "weighted" and "weights" in ensemble_result:
        config["weights"] = ensemble_result["weights"]

    config_path = output_path / "ensemble_config.json"
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2, default=str)

    return {
        "output_dir": str(output_path),
        "config_file": str(config_path),
        "exported_models": len(exported_models),
        "method": method,
    }
