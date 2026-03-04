# Bundle validator: check bundle.json schema, required files, metadata completeness.

from __future__ import annotations

import json
import logging
from pathlib import Path

from mentat.export.artifact_schema import ArtifactBundle, BundleType, REQUIRED_FILES

logger = logging.getLogger(__name__)


class BundleValidationError(Exception):
    """Raised when a bundle fails validation."""


def validate_bundle(path: Path) -> ArtifactBundle:
    """Validate an artifact bundle directory.

    Checks:
    1. ``bundle.json`` exists and parses to a valid :class:`ArtifactBundle`.
    2. ``report.md`` exists.
    3. All required files for the bundle type are present.
    4. Required metadata fields are non-null.

    Args:
        path: Path to the bundle directory.

    Returns:
        The parsed :class:`ArtifactBundle`.

    Raises:
        BundleValidationError: If any check fails (fail closed).
    """
    path = Path(path)

    if not path.is_dir():
        raise BundleValidationError(f"Bundle path is not a directory: {path}")

    # 1. bundle.json
    bundle_json = path / "bundle.json"
    if not bundle_json.is_file():
        raise BundleValidationError(f"Missing bundle.json in {path}")

    try:
        raw = json.loads(bundle_json.read_text())
    except (json.JSONDecodeError, ValueError) as exc:
        raise BundleValidationError(f"Invalid JSON in bundle.json: {exc}") from exc

    try:
        bundle = ArtifactBundle.from_dict(raw)
    except Exception as exc:
        raise BundleValidationError(f"bundle.json schema error: {exc}") from exc

    # 2. report.md
    if not (path / "report.md").is_file():
        raise BundleValidationError(f"Missing report.md in {path}")

    # 3. Required files for this bundle type
    required = REQUIRED_FILES.get(bundle.bundle_type, [])
    missing = [f for f in required if not (path / f).is_file()]
    if missing:
        raise BundleValidationError(
            f"Missing required files for {bundle.bundle_type.value} bundle: {missing}"
        )

    # 4. Required metadata
    if not bundle.name:
        raise BundleValidationError("Bundle name is empty")
    if not bundle.bundle_type:
        raise BundleValidationError("Bundle type is empty")
    if not bundle.created_at:
        raise BundleValidationError("Bundle created_at is empty")

    logger.info(
        "bundle valid type=%s name=%s path=%s",
        bundle.bundle_type.value,
        bundle.name,
        path,
    )
    return bundle
