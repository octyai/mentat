# Tests for ArtifactBundle schema and BundleType enum.

import pytest

from mentat.export.artifact_schema import ArtifactBundle, BundleType, REQUIRED_FILES


def test_bundle_type_values() -> None:
    """All bundle types are defined."""
    expected = {
        "model", "backtest_realism", "regime", "ruin",
        "convexity", "feature_importance", "vol_transition", "cross_venue",
        "strategy_inference", "strategy_artifact", "polymarket_edge",
        "portfolio_allocation", "venue_edge", "ab_test", "kalshi_edge",
        "ensemble", "walk_forward", "portfolio_backtest",
    }
    assert {bt.value for bt in BundleType} == expected


def test_required_files_per_type() -> None:
    """Every BundleType has an entry in REQUIRED_FILES."""
    for bt in BundleType:
        assert bt in REQUIRED_FILES, f"Missing REQUIRED_FILES entry for {bt}"


def test_regime_required_files() -> None:
    """Regime bundles require the 4 expected files."""
    required = REQUIRED_FILES[BundleType.REGIME]
    assert "regime_rules.json" in required
    assert "regime_labels.parquet" in required
    assert "regime_stats.json" in required
    assert "transition_matrix.json" in required


def test_artifact_bundle_valid() -> None:
    """ArtifactBundle accepts required fields and defaults the rest."""
    bundle = ArtifactBundle(
        bundle_type=BundleType.REGIME,
        name="test_bundle",
    )
    assert bundle.schema_version == 1
    assert bundle.bundle_type == BundleType.REGIME
    assert bundle.name == "test_bundle"
    assert bundle.created_at  # auto-generated
    assert bundle.files == []
    assert bundle.extra == {}


def test_artifact_bundle_with_metadata() -> None:
    """ArtifactBundle accepts optional metadata."""
    bundle = ArtifactBundle(
        bundle_type=BundleType.MODEL,
        name="my_model",
        git_commit="abc123",
        dataset_hash="def456",
        seed=42,
        hyperparameters={"C": 1.0},
        training_window={"start_ts": 1000, "end_ts": 2000},
    )
    assert bundle.git_commit == "abc123"
    assert bundle.dataset_hash == "def456"
    assert bundle.seed == 42
    assert bundle.hyperparameters == {"C": 1.0}


def test_artifact_bundle_rejects_invalid_type() -> None:
    """from_dict rejects unknown bundle types."""
    with pytest.raises(ValueError, match="Unknown bundle_type"):
        ArtifactBundle.from_dict({"bundle_type": "not_a_type", "name": "x"})


def test_artifact_bundle_round_trip() -> None:
    """to_dict / from_dict round-trip preserves fields."""
    original = ArtifactBundle(
        bundle_type=BundleType.REGIME,
        name="test",
        dataset_hash="abc",
        seed=42,
    )
    d = original.to_dict()
    restored = ArtifactBundle.from_dict(d)
    assert restored.bundle_type == BundleType.REGIME
    assert restored.name == "test"
    assert restored.dataset_hash == "abc"
    assert restored.seed == 42


def test_artifact_bundle_extra_metadata() -> None:
    """Extra field allows type-specific metadata."""
    bundle = ArtifactBundle(
        bundle_type=BundleType.RUIN,
        name="ruin_run",
        extra={"num_simulations": 10000, "block_length": 5},
    )
    assert bundle.extra["num_simulations"] == 10000


class TestOptionalONNXArtifact:
    """T6: leader_model.onnx is documented as optional."""

    def test_polymarket_edge_onnx_not_required(self):
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        # ONNX is optional for polymarket_edge bundles
        required = REQUIRED_FILES[BundleType.POLYMARKET_EDGE]
        assert "leader_model.onnx" not in required
        # edge_summary.json is still required
        assert "edge_summary.json" in required
