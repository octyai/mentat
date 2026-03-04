# Tests for strategy versioning, registry, and feature mapping.

from __future__ import annotations

import json
from pathlib import Path

import pytest


class TestStrategyStatus:
    """T1 + T2: status field and transitions."""

    def test_strategy_spec_has_status_and_compat_version(self):
        from mentat.inference.artifact import StrategySpec
        spec = StrategySpec(name="test")
        assert spec.status == "draft"
        assert spec.compatibility_version == "1"
        d = spec.to_dict()
        assert d["status"] == "draft"
        assert d["compatibility_version"] == "1"

    def test_status_in_to_dict(self):
        from mentat.inference.artifact import StrategySpec
        spec = StrategySpec(name="test", status="validated", compatibility_version="2")
        d = spec.to_dict()
        assert d["status"] == "validated"
        assert d["compatibility_version"] == "2"

    def test_strategy_status_enum(self):
        from mentat.inference.artifact import StrategyStatus
        assert StrategyStatus.DRAFT.value == "draft"
        assert StrategyStatus.VALIDATED.value == "validated"
        assert StrategyStatus.ACTIVE.value == "active"
        assert StrategyStatus.RETIRED.value == "retired"

    def test_valid_transitions(self):
        from mentat.inference.artifact import validate_status_transition
        assert validate_status_transition("draft", "validated") is True
        assert validate_status_transition("validated", "active") is True
        assert validate_status_transition("validated", "retired") is True
        assert validate_status_transition("active", "retired") is True
        assert validate_status_transition("draft", "active") is False
        assert validate_status_transition("retired", "draft") is False
        assert validate_status_transition("active", "draft") is False

    def test_invalid_status_values(self):
        from mentat.inference.artifact import validate_status_transition
        assert validate_status_transition("invalid", "draft") is False
        assert validate_status_transition("draft", "invalid") is False


class TestFeatureMapping:
    """T3: FeatureMapping dataclass + build/validate."""

    def test_build_feature_mapping(self):
        from mentat.inference.feature_mapping import build_feature_mapping
        fm = build_feature_mapping("strat1", ["feat_a", "feat_b", "feat_c"])
        assert fm.strategy_name == "strat1"
        assert fm.feature_names == ["feat_a", "feat_b", "feat_c"]
        assert fm.feature_indices == {"feat_a": 0, "feat_b": 1, "feat_c": 2}

    def test_feature_mapping_round_trip(self):
        from mentat.inference.feature_mapping import FeatureMapping, build_feature_mapping
        fm = build_feature_mapping("strat1", ["a", "b"], normalization={"a": {"mean": 0.5, "std": 0.1}})
        d = fm.to_dict()
        fm2 = FeatureMapping.from_dict(d)
        assert fm2.strategy_name == fm.strategy_name
        assert fm2.feature_names == fm.feature_names
        assert fm2.normalization == fm.normalization

    def test_validate_feature_mapping_pass(self):
        from mentat.inference.feature_mapping import build_feature_mapping, validate_feature_mapping
        fm = build_feature_mapping("s", ["a", "b"])
        ok, missing = validate_feature_mapping(fm, ["a", "b", "c"])
        assert ok is True
        assert missing == []

    def test_validate_feature_mapping_fail(self):
        from mentat.inference.feature_mapping import build_feature_mapping, validate_feature_mapping
        fm = build_feature_mapping("s", ["a", "b", "d"])
        ok, missing = validate_feature_mapping(fm, ["a", "c"])
        assert ok is False
        assert set(missing) == {"b", "d"}


class TestStrategyRegistry:
    """T4: StrategyRegistry class."""

    def _make_strategy_dir(self, tmp_path: Path, name: str, status: str = "draft") -> Path:
        d = tmp_path / name
        d.mkdir()
        spec = {"name": name, "version": "1.0.0", "status": status, "compatibility_version": "1", "rules": []}
        (d / "strategy_spec.json").write_text(json.dumps(spec))
        bundle = {"bundle_type": "strategy_artifact", "name": name, "created_at": "2026-01-01T00:00:00Z", "files": []}
        (d / "bundle.json").write_text(json.dumps(bundle))
        (d / "report.md").write_text("# Report")
        (d / "feature_mapping.json").write_text(json.dumps({"strategy_name": name, "feature_names": [], "feature_indices": {}, "normalization": {}, "compatibility_version": "1"}))
        return d

    def test_scan_and_list(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_a", "draft")
        self._make_strategy_dir(tmp_path, "strat_b", "active")
        reg = StrategyRegistry(tmp_path)
        assert reg.scan() == 2
        assert len(reg.list()) == 2
        assert len(reg.list(status="draft")) == 1
        assert len(reg.list(status="active")) == 1

    def test_get(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_x")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        entry = reg.get("strat_x")
        assert entry is not None
        assert entry["name"] == "strat_x"
        assert reg.get("nonexistent") is None

    def test_update_status(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_y", "draft")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        entry = reg.update_status("strat_y", "validated")
        assert entry["status"] == "validated"
        # Verify persisted
        spec = json.loads((tmp_path / "strat_y" / "strategy_spec.json").read_text())
        assert spec["status"] == "validated"

    def test_update_status_invalid_transition(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_z", "draft")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        with pytest.raises(ValueError, match="Invalid transition"):
            reg.update_status("strat_z", "active")


class TestBundleFeatureMapping:
    """T5 + T6: feature_mapping.json in bundles."""

    def test_strategy_artifact_requires_feature_mapping(self):
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        assert "feature_mapping.json" in REQUIRED_FILES[BundleType.STRATEGY_ARTIFACT]
