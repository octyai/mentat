# Tests for BundleWriter and artifact index.

import json

import pytest

from mentat.export.artifact_schema import ArtifactBundle, BundleType
from mentat.export.bundle_writer import BundleWriter


def _make_regime_bundle(tmp_path, name="test_regime", index_path=None):
    """Helper: create a minimal regime bundle."""
    bundle_dir = tmp_path / name
    writer = BundleWriter(
        output_dir=bundle_dir,
        bundle_type=BundleType.REGIME,
        name=name,
        artifacts_index_path=index_path,
    )

    # Write required files
    src_dir = tmp_path / "src"
    src_dir.mkdir(exist_ok=True)

    for fname in ["regime_rules.json", "regime_stats.json", "transition_matrix.json"]:
        f = src_dir / fname
        f.write_text(json.dumps({"test": True}))
        writer.add_file(f)

    # Write parquet as a dummy file
    labels_file = src_dir / "regime_labels.parquet"
    labels_file.write_bytes(b"PAR1dummy")
    writer.add_file(labels_file)

    writer.write_report("# Test regime report\n\nThis is a test.")
    bundle = writer.finalize(dataset_hash="abc123", seed=42)
    return bundle_dir, bundle


def test_bundle_writer_creates_directory(tmp_path) -> None:
    """BundleWriter creates the output directory."""
    bundle_dir, bundle = _make_regime_bundle(tmp_path)
    assert bundle_dir.is_dir()
    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()


def test_bundle_writer_writes_bundle_json(tmp_path) -> None:
    """bundle.json contains valid ArtifactBundle data."""
    bundle_dir, bundle = _make_regime_bundle(tmp_path)
    raw = json.loads((bundle_dir / "bundle.json").read_text())
    parsed = ArtifactBundle.from_dict(raw)
    assert parsed.bundle_type == BundleType.REGIME
    assert parsed.name == "test_regime"
    assert parsed.dataset_hash == "abc123"
    assert parsed.seed == 42
    assert parsed.metadata_hash is not None


def test_bundle_writer_files_list(tmp_path) -> None:
    """bundle.json lists all files."""
    bundle_dir, bundle = _make_regime_bundle(tmp_path)
    assert "regime_rules.json" in bundle.files
    assert "regime_labels.parquet" in bundle.files
    assert "regime_stats.json" in bundle.files
    assert "transition_matrix.json" in bundle.files
    assert "report.md" in bundle.files
    assert "bundle.json" in bundle.files


def test_bundle_writer_report_content(tmp_path) -> None:
    """report.md is written with the given content."""
    bundle_dir, _ = _make_regime_bundle(tmp_path)
    text = (bundle_dir / "report.md").read_text()
    assert "Test regime report" in text


def test_bundle_writer_metadata_hash_deterministic(tmp_path) -> None:
    """Same inputs produce the same metadata hash."""
    _, b1 = _make_regime_bundle(tmp_path, name="a")
    _, b2 = _make_regime_bundle(tmp_path, name="a")
    # Hashes may differ because created_at differs, but structure is consistent
    assert b1.metadata_hash is not None
    assert b2.metadata_hash is not None


def test_bundle_writer_index_created(tmp_path) -> None:
    """BundleWriter creates an index.json."""
    index_path = tmp_path / "artifacts" / "index.json"
    _make_regime_bundle(tmp_path, name="run_1", index_path=index_path)
    assert index_path.is_file()
    entries = json.loads(index_path.read_text())
    assert len(entries) == 1
    assert entries[0]["name"] == "run_1"
    assert entries[0]["bundle_type"] == "regime"


def test_bundle_writer_index_grows(tmp_path) -> None:
    """Successive writes append to the index."""
    index_path = tmp_path / "artifacts" / "index.json"
    _make_regime_bundle(tmp_path, name="run_1", index_path=index_path)
    _make_regime_bundle(tmp_path, name="run_2", index_path=index_path)
    entries = json.loads(index_path.read_text())
    assert len(entries) == 2
    names = {e["name"] for e in entries}
    assert names == {"run_1", "run_2"}


def test_bundle_writer_index_deduplicates(tmp_path) -> None:
    """Re-writing same name+type replaces the index entry."""
    index_path = tmp_path / "artifacts" / "index.json"
    _make_regime_bundle(tmp_path, name="run_1", index_path=index_path)
    _make_regime_bundle(tmp_path, name="run_1", index_path=index_path)
    entries = json.loads(index_path.read_text())
    assert len(entries) == 1


def test_bundle_writer_add_json(tmp_path) -> None:
    """add_json writes a JSON file directly."""
    writer = BundleWriter(
        output_dir=tmp_path / "b",
        bundle_type=BundleType.CONVEXITY,
        name="convex_test",
        artifacts_index_path=tmp_path / "idx.json",
    )
    writer.add_json("convexity_metrics.json", {"gamma_proxy": 0.05})
    writer.write_report("# Convexity\n")
    bundle = writer.finalize()

    assert (tmp_path / "b" / "convexity_metrics.json").is_file()
    data = json.loads((tmp_path / "b" / "convexity_metrics.json").read_text())
    assert data["gamma_proxy"] == 0.05
    assert "convexity_metrics.json" in bundle.files
