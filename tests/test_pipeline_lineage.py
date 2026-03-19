"""Tests for pipeline lineage integration (M-PRD-063)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from mentat.governance.db import GovernanceDB
from mentat.governance.service import (
    GovernanceService,
    get_governance_service,
    init_governance_service,
    reset_governance_service,
)
from tests.test_governance_db import GovernanceMockBackend


def _make_svc() -> GovernanceService:
    reset_governance_service()
    db = GovernanceDB(GovernanceMockBackend())
    return init_governance_service(db)


# ---------------------------------------------------------------------------
# Lineage recording
# ---------------------------------------------------------------------------


def test_record_lineage_from_pipeline_components() -> None:
    """Simulate what run_pipeline does: record lineage + upsert card."""
    svc = _make_svc()
    lineage_id = svc.record_lineage(
        model_id="my_model",
        dataset_hash="abc123",
        feature_hash="def456",
        config_hash="ghi789",
        metadata={"estimator": "logistic", "model_type": "classifier"},
    )
    assert lineage_id
    chain = svc.get_lineage_chain("my_model")
    assert len(chain) == 1
    assert chain[0]["dataset_hash"] == "abc123"
    reset_governance_service()


def test_model_card_from_pipeline() -> None:
    svc = _make_svc()
    card_id = svc.upsert_model_card(
        model_id="my_model",
        model_name="my_model",
        model_type="classifier",
        performance_metrics={"sharpe_ratio": 1.5, "net_pnl": 500, "win_rate": 0.6},
        feature_names=["f1", "f2", "f3"],
        hyperparameters={"estimator": "logistic", "C": 1.0},
    )
    assert card_id
    card = svc.get_model_card("my_model")
    assert card is not None
    assert card["performance_metrics"]["sharpe_ratio"] == 1.5
    assert card["feature_names"] == ["f1", "f2", "f3"]
    reset_governance_service()


def test_lineage_chain_from_retraining() -> None:
    """Simulate lineage: m1 -> m2 (retrained)."""
    svc = _make_svc()
    svc.record_lineage(model_id="m1", dataset_hash="d1")
    svc.record_lineage(model_id="m2", parent_model_id="m1", dataset_hash="d2")
    chain = svc.get_lineage_chain("m2")
    assert len(chain) == 2
    assert chain[0]["model_id"] == "m2"
    assert chain[1]["model_id"] == "m1"
    reset_governance_service()


def test_lineage_graph_from_multiple_retrains() -> None:
    svc = _make_svc()
    svc.record_lineage(model_id="m1")
    svc.record_lineage(model_id="m2", parent_model_id="m1")
    svc.record_lineage(model_id="m3", parent_model_id="m2")
    graph = svc.get_lineage_graph("m3")
    assert graph["root"] == "m1"
    assert len(graph["nodes"]) == 3
    assert len(graph["edges"]) == 2
    reset_governance_service()


# ---------------------------------------------------------------------------
# Bundle lineage.json
# ---------------------------------------------------------------------------


def test_bundle_includes_lineage_json() -> None:
    """Test that create_bundle with include_lineage writes lineage.json."""
    svc = _make_svc()
    svc.record_lineage(model_id="test_model", dataset_hash="abc")

    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts = Path(tmpdir) / "artifacts"
        artifacts.mkdir()
        # Create minimal required artifacts
        (artifacts / "test_model.onnx").write_bytes(b"fake_onnx")
        (artifacts / "test_model_feature_config.json").write_text('{"feature_names": []}')
        (artifacts / "test_model_short_doc.md").write_text("# Model")

        bundle_out = Path(tmpdir) / "bundle"
        from mentat.export.bundle import create_bundle
        create_bundle("test_model", artifacts, bundle_out, include_lineage=True)

        lineage_file = bundle_out / "test_model_lineage.json"
        assert lineage_file.is_file()
        data = json.loads(lineage_file.read_text())
        assert data["model_id"] == "test_model"
        assert len(data["chain"]) == 1
    reset_governance_service()


def test_bundle_without_lineage() -> None:
    """Test that bundle works fine without lineage flag."""
    reset_governance_service()
    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts = Path(tmpdir) / "artifacts"
        artifacts.mkdir()
        (artifacts / "test_model.onnx").write_bytes(b"fake_onnx")
        (artifacts / "test_model_feature_config.json").write_text('{"feature_names": []}')
        (artifacts / "test_model_short_doc.md").write_text("# Model")

        bundle_out = Path(tmpdir) / "bundle"
        from mentat.export.bundle import create_bundle
        create_bundle("test_model", artifacts, bundle_out, include_lineage=False)
        assert not (bundle_out / "test_model_lineage.json").exists()


def test_bundle_lineage_skipped_without_governance() -> None:
    """When governance is not initialized, lineage is silently skipped."""
    reset_governance_service()
    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts = Path(tmpdir) / "artifacts"
        artifacts.mkdir()
        (artifacts / "test_model.onnx").write_bytes(b"fake_onnx")
        (artifacts / "test_model_feature_config.json").write_text('{"feature_names": []}')
        (artifacts / "test_model_short_doc.md").write_text("# Model")

        bundle_out = Path(tmpdir) / "bundle"
        from mentat.export.bundle import create_bundle
        # Should not raise even though governance is not initialized
        create_bundle("test_model", artifacts, bundle_out, include_lineage=True)
        assert not (bundle_out / "test_model_lineage.json").exists()


def test_lineage_with_model_card_update() -> None:
    """Test that both lineage and card update work together."""
    svc = _make_svc()
    lid = svc.record_lineage(model_id="m1", dataset_hash="d1")
    svc.upsert_model_card(
        model_id="m1",
        model_name="MyModel",
        lineage_id=lid,
        performance_metrics={"sharpe": 2.0},
    )
    card = svc.get_model_card("m1")
    assert card is not None
    assert card["lineage_id"] == lid
    reset_governance_service()
