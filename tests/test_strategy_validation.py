# Tests for strategy dry-run validation (Phase 3b PRDM2).

from __future__ import annotations

import json
from pathlib import Path

import pytest


class TestValidateStrategy:
    """T4: validate_strategy() dry-run pipeline."""

    def _make_valid_bundle(self, tmp_path: Path) -> Path:
        d = tmp_path / "test_strat"
        d.mkdir()
        spec = {
            "name": "test_strat",
            "version": "1.0.0",
            "status": "draft",
            "compatibility_version": "1",
            "rules": [{"condition": "x > 0.5", "confidence": 0.7, "lift": 1.2}],
            "feature_contract": {"feature_names": ["a", "b"]},
        }
        (d / "strategy_spec.json").write_text(json.dumps(spec))
        (d / "feature_mapping.json").write_text(json.dumps({
            "strategy_name": "test_strat",
            "compatibility_version": "1",
            "feature_names": ["a", "b"],
            "feature_indices": {"a": 0, "b": 1},
            "normalization": {},
        }))
        (d / "bundle.json").write_text(json.dumps({"bundle_type": "strategy_artifact", "name": "test_strat"}))
        (d / "report.md").write_text("# Report")
        return d

    def test_valid_bundle(self, tmp_path: Path):
        from mentat.inference.dry_run import validate_strategy
        d = self._make_valid_bundle(tmp_path)
        result = validate_strategy(d)
        assert result["valid"] is True
        assert result["n_passed"] == result["n_checks"]
        assert len(result["errors"]) == 0

    def test_missing_files(self, tmp_path: Path):
        from mentat.inference.dry_run import validate_strategy
        d = tmp_path / "incomplete"
        d.mkdir()
        result = validate_strategy(d)
        assert result["valid"] is False
        assert any("Missing required file" in e for e in result["errors"])

    def test_invalid_status(self, tmp_path: Path):
        from mentat.inference.dry_run import validate_strategy
        d = tmp_path / "bad_status"
        d.mkdir()
        spec = {
            "name": "bad_status",
            "version": "1.0.0",
            "status": "unknown_status",
            "compatibility_version": "1",
            "rules": [],
        }
        (d / "strategy_spec.json").write_text(json.dumps(spec))
        (d / "feature_mapping.json").write_text(json.dumps({
            "strategy_name": "bad_status",
            "compatibility_version": "1",
            "feature_names": [],
            "feature_indices": {},
            "normalization": {},
        }))
        (d / "bundle.json").write_text(json.dumps({"bundle_type": "strategy_artifact", "name": "bad_status"}))
        (d / "report.md").write_text("# Report")
        result = validate_strategy(d)
        assert result["valid"] is False
        assert any("Invalid status" in e for e in result["errors"])

    def test_feature_mapping_mismatch(self, tmp_path: Path):
        from mentat.inference.dry_run import validate_strategy
        d = tmp_path / "mismatch"
        d.mkdir()
        spec = {
            "name": "mismatch",
            "version": "1.0.0",
            "status": "draft",
            "compatibility_version": "1",
            "rules": [],
            "feature_contract": {"feature_names": ["a", "b", "c"]},
        }
        (d / "strategy_spec.json").write_text(json.dumps(spec))
        # feature_mapping only has ["a", "b"] — mismatches spec ["a", "b", "c"]
        (d / "feature_mapping.json").write_text(json.dumps({
            "strategy_name": "mismatch",
            "compatibility_version": "1",
            "feature_names": ["a", "b"],
            "feature_indices": {"a": 0, "b": 1},
            "normalization": {},
        }))
        (d / "bundle.json").write_text(json.dumps({"bundle_type": "strategy_artifact", "name": "mismatch"}))
        (d / "report.md").write_text("# Report")
        result = validate_strategy(d)
        assert result["valid"] is False
        assert any("don't match" in e for e in result["errors"])

    def test_result_structure(self, tmp_path: Path):
        from mentat.inference.dry_run import validate_strategy
        d = self._make_valid_bundle(tmp_path)
        result = validate_strategy(d)
        assert "valid" in result
        assert "strategy_dir" in result
        assert "checks" in result
        assert "errors" in result
        assert "n_checks" in result
        assert "n_passed" in result
        assert isinstance(result["checks"], list)
        assert isinstance(result["errors"], list)
        for chk in result["checks"]:
            assert "check" in chk
            assert "passed" in chk


class TestStrategyAPI:
    """T1-T3, T5: Strategy API endpoints."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from mentat.api.app import app
        return TestClient(app)

    def test_list_strategies_empty(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        resp = client.get("/api/strategies")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_strategies_with_filter(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        # Create a strategy bundle
        d = tmp_path / "strat1"
        d.mkdir()
        (d / "strategy_spec.json").write_text(json.dumps({
            "name": "strat1", "version": "1.0.0", "status": "active",
            "compatibility_version": "1", "rules": [],
        }))
        (d / "bundle.json").write_text(json.dumps({
            "bundle_type": "strategy_artifact", "name": "strat1",
            "created_at": "2026-01-01T00:00:00Z",
        }))
        resp = client.get("/api/strategies?status=active")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

        resp = client.get("/api/strategies?status=draft")
        assert resp.status_code == 200
        assert len(resp.json()) == 0

    def test_list_strategies_no_filter(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        for name, status in [("s1", "draft"), ("s2", "active")]:
            d = tmp_path / name
            d.mkdir()
            (d / "strategy_spec.json").write_text(json.dumps({
                "name": name, "version": "1.0.0", "status": status,
                "compatibility_version": "1", "rules": [],
            }))
            (d / "bundle.json").write_text(json.dumps({
                "bundle_type": "strategy_artifact", "name": name,
                "created_at": "2026-01-01T00:00:00Z",
            }))
        resp = client.get("/api/strategies")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_get_strategy_not_found(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        resp = client.get("/api/strategies/nonexistent")
        assert resp.status_code == 404

    def test_get_strategy_detail(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        d = tmp_path / "strat2"
        d.mkdir()
        (d / "strategy_spec.json").write_text(json.dumps({
            "name": "strat2", "version": "1.0.0", "status": "draft",
            "compatibility_version": "1", "rules": [],
        }))
        (d / "bundle.json").write_text(json.dumps({
            "bundle_type": "strategy_artifact", "name": "strat2",
            "created_at": "2026-01-01T00:00:00Z",
        }))
        resp = client.get("/api/strategies/strat2")
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "strat2"
        assert data["spec"]["status"] == "draft"
        assert "path" in data
        assert "spec" in data

    def test_activate_strategy(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        d = tmp_path / "strat3"
        d.mkdir()
        (d / "strategy_spec.json").write_text(json.dumps({
            "name": "strat3", "version": "1.0.0", "status": "draft",
            "compatibility_version": "1", "rules": [],
        }))
        (d / "bundle.json").write_text(json.dumps({
            "bundle_type": "strategy_artifact", "name": "strat3",
            "created_at": "2026-01-01T00:00:00Z",
        }))
        resp = client.post("/api/strategies/strat3/activate", json={"status": "validated"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "validated"
        assert "message" in resp.json()

    def test_activate_invalid_transition(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        d = tmp_path / "strat4"
        d.mkdir()
        (d / "strategy_spec.json").write_text(json.dumps({
            "name": "strat4", "version": "1.0.0", "status": "draft",
            "compatibility_version": "1", "rules": [],
        }))
        (d / "bundle.json").write_text(json.dumps({
            "bundle_type": "strategy_artifact", "name": "strat4",
            "created_at": "2026-01-01T00:00:00Z",
        }))
        resp = client.post("/api/strategies/strat4/activate", json={"status": "active"})
        assert resp.status_code == 400

    def test_activate_strategy_not_found(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        resp = client.post("/api/strategies/ghost/activate", json={"status": "validated"})
        assert resp.status_code == 400

    def test_validate_strategy_endpoint(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        d = tmp_path / "strat5"
        d.mkdir()
        (d / "strategy_spec.json").write_text(json.dumps({
            "name": "strat5", "version": "1.0.0", "status": "draft",
            "compatibility_version": "1", "rules": [],
            "feature_contract": {"feature_names": ["a"]},
        }))
        (d / "feature_mapping.json").write_text(json.dumps({
            "strategy_name": "strat5", "compatibility_version": "1",
            "feature_names": ["a"], "feature_indices": {"a": 0}, "normalization": {},
        }))
        (d / "bundle.json").write_text(json.dumps({
            "bundle_type": "strategy_artifact", "name": "strat5",
            "created_at": "2026-01-01T00:00:00Z",
        }))
        (d / "report.md").write_text("# Report")
        resp = client.post("/api/strategies/strat5/validate")
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True

    def test_validate_strategy_not_found(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        resp = client.post("/api/strategies/ghost/validate")
        assert resp.status_code == 404

    def test_list_strategies_response_shape(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path))
        d = tmp_path / "shape_strat"
        d.mkdir()
        (d / "strategy_spec.json").write_text(json.dumps({
            "name": "shape_strat", "version": "2.0.0", "status": "validated",
            "compatibility_version": "2", "rules": [],
        }))
        (d / "bundle.json").write_text(json.dumps({
            "bundle_type": "strategy_artifact", "name": "shape_strat",
            "created_at": "2026-02-01T00:00:00Z",
        }))
        resp = client.get("/api/strategies")
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) == 1
        item = items[0]
        for key in ("id", "name", "version", "status", "compatibility_version", "bundle_type", "created_at"):
            assert key in item, f"missing key: {key}"
        assert item["name"] == "shape_strat"
        assert item["version"] == "2.0.0"
        assert item["compatibility_version"] == "2"
