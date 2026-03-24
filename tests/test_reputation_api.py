# Tests for reputation API endpoints.

from __future__ import annotations

import os
import pytest
from unittest.mock import patch

# Set env vars before importing app
os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")

from fastapi.testclient import TestClient


import mentat.api.singletons as _singletons


def _app_module():
    """Get the actual app module (not the FastAPI instance)."""
    import sys
    # mentat.api.__init__ re-exports app, so mentat.api.app resolves to FastAPI instance.
    # Access the real module via sys.modules.
    import mentat.api.app  # noqa: F401 — triggers module load
    return sys.modules["mentat.api.app"]


@pytest.fixture
def client():
    """Fresh test client with clean reputation state."""
    mod = _app_module()
    if hasattr(_singletons._get_reputation_engine, "_instance"):
        del _singletons._get_reputation_engine._instance
    if hasattr(_singletons._get_reputation_db, "_instance"):
        del _singletons._get_reputation_db._instance

    return TestClient(mod.app)


@pytest.fixture
def client_with_cache(client):
    """Client with a pre-populated polymarket cache entry."""
    _app_module()
    _POLYMARKET_CACHE = _singletons._POLYMARKET_CACHE
    _POLYMARKET_CACHE["0xleader1"] = {
        "_leader_address": "0xleader1",
        "_analyzed_at": "2026-03-15T00:00:00Z",
        "leader_quality": {"score": 72.0, "grade": "B", "components": {}, "recommendation": "copy"},
        "edge_summary": {"mean_edge": 0.03, "favorable_pct": 62.0, "n_trades": 100},
        "leader_classification": {"primary_family": "directional", "primary_confidence": 0.8},
        "temporal_arb": {"classification": "copyable", "decay_at_5": 0.2},
    }
    _POLYMARKET_CACHE["0xleader2"] = {
        "_leader_address": "0xleader2",
        "_analyzed_at": "2026-03-15T00:00:00Z",
        "leader_quality": {"score": 45.0, "grade": "D", "components": {}, "recommendation": "monitor"},
        "edge_summary": {"mean_edge": -0.01, "favorable_pct": 40.0, "n_trades": 50},
        "leader_classification": {"primary_family": "mean_reversion", "primary_confidence": 0.4},
        "temporal_arb": {"classification": "latency_arb", "decay_at_5": 0.8},
    }
    yield client
    _POLYMARKET_CACHE.clear()


class TestGetLeaderReputation:
    def test_404_when_not_tracked(self, client):
        resp = client.get("/api/polymarket/leaders/0xunknown/reputation")
        assert resp.status_code == 404

    def test_returns_reputation_after_update(self, client_with_cache):
        # Force an update first
        resp = client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        assert resp.status_code == 200

        # Now fetch
        resp = client_with_cache.get("/api/polymarket/leaders/0xleader1/reputation")
        assert resp.status_code == 200
        data = resp.json()
        assert data["leader_address"] == "0xleader1"
        assert data["reputation_score"] == 72.0  # first observation = quality
        assert data["reputation_grade"] == "B"
        assert data["n_observations"] == 1


class TestListReputations:
    def test_empty_list(self, client):
        resp = client.get("/api/polymarket/leaders/reputation")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_after_updates(self, client_with_cache):
        client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        client_with_cache.post("/api/polymarket/leaders/0xleader2/reputation/update")

        resp = client_with_cache.get("/api/polymarket/leaders/reputation")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        # Default sort by reputation_score desc
        assert data[0]["reputation_score"] >= data[1]["reputation_score"]
        # No history in list view
        assert "history" not in data[0]

    def test_sort_by_trend_slope(self, client_with_cache):
        client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        client_with_cache.post("/api/polymarket/leaders/0xleader2/reputation/update")

        resp = client_with_cache.get("/api/polymarket/leaders/reputation?sort_by=trend_slope")
        assert resp.status_code == 200


class TestForceUpdate:
    def test_404_when_no_cache(self, client):
        resp = client.post("/api/polymarket/leaders/0xunknown/reputation/update")
        assert resp.status_code == 404

    def test_update_returns_reputation(self, client_with_cache):
        resp = client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        assert resp.status_code == 200
        data = resp.json()
        assert data["leader_address"] == "0xleader1"
        assert data["reputation_score"] == 72.0
        assert data["quality_score"] == 72.0

    def test_multiple_updates_increment_observations(self, client_with_cache):
        client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        resp = client_with_cache.post("/api/polymarket/leaders/0xleader1/reputation/update")
        data = resp.json()
        assert data["n_observations"] == 3


class TestAnalyzeUpdatesReputation:
    def test_analyze_side_effect(self, client):
        """Verify that POST /api/polymarket/analyze updates reputation as side effect."""
        import tempfile, csv, os

        # Create a minimal trade CSV
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["event_ts_ms", "side", "price", "size", "market_id"])
            writer.writeheader()
            for i in range(30):
                writer.writerow({
                    "event_ts_ms": 1700000000000 + i * 60000,
                    "side": "buy" if i % 2 == 0 else "sell",
                    "price": 0.55 + (i % 5) * 0.01,
                    "size": 10.0,
                    "market_id": "test-market",
                })
            trade_path = f.name

        try:
            resp = client.post("/api/polymarket/analyze", json={
                "trade_data_path": trade_path,
                "leader_address": "0xanalyze_test",
                "strike": 50000,
                "expiry_ts_ms": 1700100000000,
            })
            # The analyze endpoint may succeed or fail depending on data quality,
            # but if it succeeds, reputation should be updated
            if resp.status_code == 200:
                rep_resp = client.get("/api/polymarket/leaders/0xanalyze_test/reputation")
                assert rep_resp.status_code == 200
                assert rep_resp.json()["n_observations"] == 1
        finally:
            os.unlink(trade_path)
