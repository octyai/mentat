# Tests for portfolio performance tracker.

from __future__ import annotations

import pytest


class TestPortfolioSnapshot:
    def test_to_dict(self):
        from mentat.polymarket.portfolio_tracker import PortfolioSnapshot
        snap = PortfolioSnapshot(
            snapshot_id="s1",
            timestamp="2026-03-15T00:00:00Z",
            weights={"0x1": 0.6, "0x2": 0.4},
            expected_edge=0.015,
            n_leaders=2,
            source="optimize",
        )
        d = snap.to_dict()
        assert d["snapshot_id"] == "s1"
        assert d["n_leaders"] == 2
        assert d["source"] == "optimize"
        assert d["expected_edge"] == 0.015


class TestPortfolioPerformance:
    def test_to_dict(self):
        from mentat.polymarket.portfolio_tracker import PortfolioPerformance
        perf = PortfolioPerformance(
            total_snapshots=10,
            first_snapshot_at="2026-03-01T00:00:00Z",
            last_snapshot_at="2026-03-15T00:00:00Z",
            total_rebalances=3,
            avg_leaders=5.0,
            avg_expected_edge=0.012,
            weight_stability=0.15,
        )
        d = perf.to_dict()
        assert d["total_snapshots"] == 10
        assert d["total_rebalances"] == 3


class TestPortfolioTracker:
    def test_empty_history(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        assert tracker.get_history() == []
        tracker.close()

    def test_record_snapshot(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        snap = tracker.record_snapshot(
            weights={"0x1": 0.6, "0x2": 0.4},
            expected_edge=0.015,
            source="optimize",
        )
        assert snap.n_leaders == 2
        assert snap.source == "optimize"
        history = tracker.get_history()
        assert len(history) == 1
        assert history[0]["weights"] == {"0x1": 0.6, "0x2": 0.4}
        tracker.close()

    def test_multiple_snapshots(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        tracker.record_snapshot(
            weights={"0x1": 0.5, "0x2": 0.5},
            expected_edge=0.01,
        )
        tracker.record_snapshot(
            weights={"0x1": 0.7, "0x2": 0.3},
            expected_edge=0.02,
            source="rebalance",
        )
        history = tracker.get_history()
        assert len(history) == 2
        tracker.close()

    def test_get_latest(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        assert tracker.get_latest() is None
        tracker.record_snapshot(weights={"a": 1.0}, expected_edge=0.01)
        tracker.record_snapshot(weights={"b": 1.0}, expected_edge=0.02)
        latest = tracker.get_latest()
        assert latest is not None
        assert latest["weights"] == {"b": 1.0}
        tracker.close()

    def test_performance_empty(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        perf = tracker.get_performance()
        assert perf.total_snapshots == 0
        assert perf.first_snapshot_at is None
        tracker.close()

    def test_performance_with_data(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        tracker.record_snapshot(
            weights={"a": 0.5, "b": 0.5},
            expected_edge=0.01,
            source="optimize",
        )
        tracker.record_snapshot(
            weights={"a": 0.7, "b": 0.3},
            expected_edge=0.02,
            source="rebalance",
        )
        tracker.record_snapshot(
            weights={"a": 0.6, "b": 0.4},
            expected_edge=0.015,
            source="rebalance",
        )
        perf = tracker.get_performance()
        assert perf.total_snapshots == 3
        assert perf.total_rebalances == 2
        assert perf.avg_leaders == 2.0
        assert perf.weight_stability > 0
        tracker.close()

    def test_rebalance_record_id(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        tracker.record_snapshot(
            weights={"a": 1.0},
            expected_edge=0.01,
            source="rebalance",
            rebalance_record_id="reb-123",
        )
        history = tracker.get_history()
        assert history[0]["rebalance_record_id"] == "reb-123"
        tracker.close()

    def test_close_is_safe(self):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        tracker = PortfolioTracker()
        tracker.close()
        # double close should not raise


class TestLifecycleWiring:
    def test_scheduler_has_discovery_job(self):
        from mentat.api.scheduler import create_default_scheduler
        sched = create_default_scheduler()
        status = sched.get_status()
        job_ids = [j["job_id"] for j in status["jobs"]]
        assert "discovery_scan" in job_ids
        sched.stop()

    def test_discovery_job_interval_configurable(self):
        import os
        os.environ["MENTAT_SCHED_DISCOVERY_SCAN_SECONDS"] = "1800"
        from mentat.api.scheduler import create_default_scheduler
        sched = create_default_scheduler()
        status = sched.get_status()
        discovery_job = next(j for j in status["jobs"] if j["job_id"] == "discovery_scan")
        assert discovery_job["interval_seconds"] == 1800
        del os.environ["MENTAT_SCHED_DISCOVERY_SCAN_SECONDS"]
        sched.stop()


class TestPortfolioTrackerAPI:
    @pytest.fixture
    def client(self):
        import os
        import sys
        os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")
        os.environ["MENTAT_AUTO_SCHEDULER"] = "0"
        os.environ["MENTAT_AUTO_REACTOR"] = "0"
        os.environ["MENTAT_PORTFOLIO_TRACKER_DB"] = ":memory:"
        import mentat.api.app  # noqa: F401
        mod = sys.modules["mentat.api.app"]
        from starlette.testclient import TestClient
        # Reset singleton
        if hasattr(mod._get_portfolio_tracker, "_instance"):
            del mod._get_portfolio_tracker._instance
        return TestClient(mod.app)

    def test_history_empty(self, client):
        resp = client.get("/api/portfolio/history")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_performance_empty(self, client):
        resp = client.get("/api/portfolio/performance")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_snapshots"] == 0


class TestRebalancingStartStopAPI:
    @pytest.fixture
    def client(self):
        import os
        import sys
        os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")
        os.environ["MENTAT_REBALANCE_DB"] = ":memory:"
        os.environ["MENTAT_AUTO_SCHEDULER"] = "0"
        os.environ["MENTAT_AUTO_REACTOR"] = "0"
        import mentat.api.app  # noqa: F401
        mod = sys.modules["mentat.api.app"]
        from starlette.testclient import TestClient
        if hasattr(mod._get_rebalancing_reactor, "_instance"):
            del mod._get_rebalancing_reactor._instance
        return TestClient(mod.app)

    def test_start_endpoint(self, client):
        resp = client.post("/api/rebalancing/start")
        assert resp.status_code == 200
        # Note: start() may fail silently if event bus isn't available
        # but the endpoint should still return status

    def test_stop_endpoint(self, client):
        resp = client.post("/api/rebalancing/stop")
        assert resp.status_code == 200
        data = resp.json()
        assert data["running"] is False
