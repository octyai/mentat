# Bundle artifact: ONNX + feature config + short doc in a directory or ZIP.

from __future__ import annotations

import json
import logging
import shutil
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)


def create_bundle(
    model_name: str,
    artifacts_dir: Path,
    bundle_out: Path,
    *,
    as_zip: bool | None = None,
    write_bundle_json: bool = False,
    include_lineage: bool = False,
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
        write_bundle_json: If True, also write a ``bundle.json`` using the ArtifactBundle
            schema (model type) and append to the artifacts index.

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
    optional_suffixes = ["_feature_stats.json", "_data_manifest.json", "_manifest.json", "_feature_importance.json", "_cv_report.json", "_calibration_params.json", "_roc_report.json"]
    optional_paths = [artifacts_dir / f"{model_name}{s}" for s in optional_suffixes]
    files_to_bundle: list[Path] = [onnx_path, feature_config_path, short_doc_path]
    files_to_bundle.extend(p for p in optional_paths if p.is_file())

    # Optionally write lineage.json from governance DB
    if include_lineage:
        try:
            from mentat.governance.service import get_governance_service
            gov = get_governance_service()
            if gov is not None:
                chain = gov.get_lineage_chain(model_name)
                if chain:
                    lineage_path = artifacts_dir / f"{model_name}_lineage.json"
                    with open(lineage_path, "w", encoding="utf-8") as f:
                        json.dump({"model_id": model_name, "chain": chain}, f, indent=2, default=str)
                    files_to_bundle.append(lineage_path)
                    logger.info("lineage.json added to bundle for %s", model_name)
        except Exception as e:
            logger.debug("lineage.json skipped: %s", e)

    if as_zip is None:
        as_zip = bundle_out.suffix.lower() == ".zip"
    if as_zip and bundle_out.suffix.lower() != ".zip":
        bundle_out = Path(str(bundle_out) + ".zip")

    if as_zip:
        with zipfile.ZipFile(bundle_out, "w", zipfile.ZIP_DEFLATED) as zf:
            for src in files_to_bundle:
                zf.write(src, src.name)
        logger.info("bundle created path=%s files=%d format=zip", bundle_out, len(files_to_bundle))
        return bundle_out

    # Directory bundle: bundle_out is the directory path
    bundle_dir = bundle_out
    bundle_dir.mkdir(parents=True, exist_ok=True)
    for src in files_to_bundle:
        dest = bundle_dir / src.name
        if dest.resolve() != src.resolve():
            shutil.copy2(src, dest)

    # Optionally write bundle.json + update index via BundleWriter
    if write_bundle_json:
        from mentat.export.artifact_schema import BundleType
        from mentat.export.bundle_writer import BundleWriter

        writer = BundleWriter(
            output_dir=bundle_dir,
            bundle_type=BundleType.MODEL,
            name=model_name,
        )
        # Register already-copied files (don't re-copy)
        writer._files = [src.name for src in files_to_bundle]
        # Use short_doc as report.md content
        writer._report_written = True
        if "report.md" not in writer._files:
            report_dest = bundle_dir / "report.md"
            if not report_dest.is_file():
                shutil.copy2(short_doc_path, report_dest)
            writer._files.append("report.md")
        writer.finalize()

    logger.info("bundle created path=%s files=%d format=dir", bundle_dir, len(files_to_bundle))
    return bundle_dir
