# Tests for bundle validator.

import json

import pytest

from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import BundleValidationError, validate_bundle
from mentat.export.bundle_writer import BundleWriter


def _write_valid_regime_bundle(tmp_path, name="valid_regime"):
    """Create a valid regime bundle for testing."""
    bundle_dir = tmp_path / name
    writer = BundleWriter(
        output_dir=bundle_dir,
        bundle_type=BundleType.REGIME,
        name=name,
        artifacts_index_path=tmp_path / "index.json",
    )
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    for fname in ["regime_rules.json", "regime_stats.json", "transition_matrix.json"]:
        f = src / fname
        f.write_text(json.dumps({"test": True}))
        writer.add_file(f)
    labels = src / "regime_labels.parquet"
    labels.write_bytes(b"PAR1dummy")
    writer.add_file(labels)
    writer.write_report("# Regime report\n")
    writer.finalize()
    return bundle_dir


def test_validate_valid_bundle(tmp_path) -> None:
    """Valid regime bundle passes validation."""
    bundle_dir = _write_valid_regime_bundle(tmp_path)
    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.REGIME
    assert bundle.name == "valid_regime"


def test_validate_missing_bundle_json(tmp_path) -> None:
    """Missing bundle.json fails."""
    bundle_dir = tmp_path / "empty"
    bundle_dir.mkdir()
    with pytest.raises(BundleValidationError, match="Missing bundle.json"):
        validate_bundle(bundle_dir)


def test_validate_invalid_json(tmp_path) -> None:
    """Corrupt bundle.json fails."""
    bundle_dir = tmp_path / "corrupt"
    bundle_dir.mkdir()
    (bundle_dir / "bundle.json").write_text("{bad json")
    with pytest.raises(BundleValidationError, match="Invalid JSON"):
        validate_bundle(bundle_dir)


def test_validate_missing_report(tmp_path) -> None:
    """Missing report.md fails."""
    bundle_dir = tmp_path / "no_report"
    bundle_dir.mkdir()
    (bundle_dir / "bundle.json").write_text(json.dumps({
        "schema_version": 1,
        "bundle_type": "regime",
        "name": "test",
        "created_at": "2026-01-01T00:00:00Z",
        "files": [],
    }))
    with pytest.raises(BundleValidationError, match="Missing report.md"):
        validate_bundle(bundle_dir)


def test_validate_missing_required_file(tmp_path) -> None:
    """Missing a type-specific required file fails."""
    bundle_dir = _write_valid_regime_bundle(tmp_path, name="incomplete")
    # Remove one required file
    (bundle_dir / "transition_matrix.json").unlink()
    with pytest.raises(BundleValidationError, match="Missing required files.*transition_matrix.json"):
        validate_bundle(bundle_dir)


def test_validate_not_a_directory(tmp_path) -> None:
    """Non-directory path fails."""
    f = tmp_path / "not_a_dir.txt"
    f.write_text("hello")
    with pytest.raises(BundleValidationError, match="not a directory"):
        validate_bundle(f)


def test_validate_model_bundle(tmp_path) -> None:
    """Model bundles pass with just bundle.json and report.md (no extra required files)."""
    bundle_dir = tmp_path / "model_bundle"
    bundle_dir.mkdir()
    (bundle_dir / "bundle.json").write_text(json.dumps({
        "schema_version": 1,
        "bundle_type": "model",
        "name": "my_model",
        "created_at": "2026-01-01T00:00:00Z",
        "files": ["bundle.json", "report.md"],
    }))
    (bundle_dir / "report.md").write_text("# Model report\n")
    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.MODEL


def test_validate_convexity_bundle(tmp_path) -> None:
    """Convexity bundles require convexity_metrics.json."""
    bundle_dir = tmp_path / "convex"
    writer = BundleWriter(
        output_dir=bundle_dir,
        bundle_type=BundleType.CONVEXITY,
        name="convex_test",
        artifacts_index_path=tmp_path / "idx.json",
    )
    writer.add_json("convexity_metrics.json", {"gamma_proxy": 0.05})
    writer.write_report("# Convexity report\n")
    writer.finalize()
    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.CONVEXITY
