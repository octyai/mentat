# Bundle artifact: ONNX + feature config + short doc in a directory or ZIP.

from __future__ import annotations

import zipfile
from pathlib import Path


def create_bundle(
    model_name: str,
    artifacts_dir: Path,
    bundle_out: Path,
    *,
    as_zip: bool | None = None,
) -> Path:
    """Create a single bundle (directory or ZIP) with ONNX, feature_config, and short_doc.

    Copies {model_name}.onnx, {model_name}_feature_config.json, and {model_name}_short_doc.md
    from artifacts_dir into bundle_out (a directory) or bundle_out.zip (a ZIP file).
    Also includes optional artifacts when present: feature_stats.json, data_manifest.json,
    manifest.json, feature_importance.json.

    Args:
        model_name: Base name of the model (e.g. "my_model").
        artifacts_dir: Directory containing the three artifact files.
        bundle_out: Output path. If as_zip is True or path ends with .zip, create a ZIP;
            otherwise create a directory (and add a trailing _bundle if bundle_out is a
            single path component to avoid overwriting a file).
        as_zip: If True, write a ZIP; if False, write a directory. If None, infer from
            bundle_out.suffix == ".zip".

    Returns:
        Path to the created bundle (directory or .zip file).

    Raises:
        FileNotFoundError: If any of the three artifact files are missing.
    """
    artifacts_dir = Path(artifacts_dir)
    bundle_out = Path(bundle_out)
    onnx_path = artifacts_dir / f"{model_name}.onnx"
    feature_config_path = artifacts_dir / f"{model_name}_feature_config.json"
    short_doc_path = artifacts_dir / f"{model_name}_short_doc.md"

    for p in (onnx_path, feature_config_path, short_doc_path):
        if not p.is_file():
            raise FileNotFoundError(f"Bundle artifact not found: {p}")

    # Optional artifacts: include when present (for drift, reproducibility, importance, CV).
    optional_suffixes = ["_feature_stats.json", "_data_manifest.json", "_manifest.json", "_feature_importance.json", "_cv_report.json", "_calibration_params.json"]
    optional_paths = [artifacts_dir / f"{model_name}{s}" for s in optional_suffixes]
    files_to_bundle: list[Path] = [onnx_path, feature_config_path, short_doc_path]
    files_to_bundle.extend(p for p in optional_paths if p.is_file())

    if as_zip is None:
        as_zip = bundle_out.suffix.lower() == ".zip"
    if as_zip and bundle_out.suffix.lower() != ".zip":
        bundle_out = Path(str(bundle_out) + ".zip")

    if as_zip:
        with zipfile.ZipFile(bundle_out, "w", zipfile.ZIP_DEFLATED) as zf:
            for src in files_to_bundle:
                zf.write(src, src.name)
        return bundle_out

    # Directory bundle: bundle_out is the directory path
    bundle_dir = bundle_out
    bundle_dir.mkdir(parents=True, exist_ok=True)
    import shutil
    for src in files_to_bundle:
        dest = bundle_dir / src.name
        if dest.resolve() != src.resolve():
            shutil.copy2(src, dest)
    return bundle_dir
