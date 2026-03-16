# Tests for leader discovery pipeline.

from __future__ import annotations

import pytest


class TestDiscoveryStatus:
    def test_default_status(self):
        from mentat.polymarket.discovery import DiscoveryStatus
        status = DiscoveryStatus()
        assert status.running is False
        assert status.last_scan_at is None
        assert status.candidates_found == 0

    def test_to_dict(self):
        from mentat.polymarket.discovery import DiscoveryStatus
        status = DiscoveryStatus(
            running=True, last_scan_at="2026-03-15T00:00:00Z",
            candidates_found=10, candidates_passing=5,
        )
        d = status.to_dict()
        assert d["running"] is True
        assert d["candidates_found"] == 10
        assert d["candidates_passing"] == 5


class TestDiscoveryCandidate:
    def test_to_dict(self):
        from mentat.polymarket.discovery import DiscoveryCandidate
        c = DiscoveryCandidate(
            address="0x1", handle="leader1", venue="polymarket",
            quality_score=75.0, quality_grade="B",
            recommendation="copy", pnl_usd=10000.0,
            win_rate=0.65, n_trades=100,
            discovered_at="2026-03-15T00:00:00Z",
            strategy_family="directional",
        )
        d = c.to_dict()
        assert d["address"] == "0x1"
        assert d["quality_grade"] == "B"
        assert d["pnl_usd"] == 10000.0

    def test_pnl_rounded(self):
        from mentat.polymarket.discovery import DiscoveryCandidate
        c = DiscoveryCandidate(
            address="0x1", handle="h", venue="p",
            quality_score=50.0, quality_grade="C",
            recommendation="monitor", pnl_usd=1234.567,
            win_rate=0.55556, n_trades=10,
            discovered_at="2026-03-15T00:00:00Z",
        )
        d = c.to_dict()
        assert d["pnl_usd"] == 1234.57
        assert d["win_rate"] == 0.5556


class TestDiscoveryPipeline:
    def test_pipeline_init(self):
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        status = pipeline.status
        assert status.running is False
        assert status.candidates_found == 0

    def test_candidates_empty_initially(self):
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        assert pipeline.candidates == []

    def test_status_is_copy(self):
        """Status returns a copy, not a reference."""
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        s1 = pipeline.status
        s2 = pipeline.status
        assert s1 is not s2

    def test_known_addresses_tracking(self):
        """Pipeline tracks known addresses to identify new candidates."""
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        assert len(pipeline._known_addresses) == 0

    def test_min_quality_filter(self):
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline(min_quality=60.0)
        assert pipeline.min_quality == 60.0


class TestDiscoveryAPI:
    @pytest.fixture
    def client(self):
        import os
        import sys
        os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")
        import mentat.api.app  # noqa: F401
        mod = sys.modules["mentat.api.app"]
        from starlette.testclient import TestClient
        return TestClient(mod.app)

    def test_status_endpoint(self, client):
        resp = client.get("/api/discovery/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "running" in data
        assert "candidates_found" in data

    def test_candidates_empty(self, client):
        resp = client.get("/api/discovery/candidates")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_candidates_with_quality_filter(self, client):
        resp = client.get("/api/discovery/candidates?min_quality=90")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
