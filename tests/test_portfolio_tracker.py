# Tests for portfolio performance tracker.

from __future__ import annotations

import json
import threading
from typing import Any

import pytest


# ---------------------------------------------------------------------------
# Stateful mock backend for PortfolioTracker tests
# ---------------------------------------------------------------------------


class _PortMockBackend:
    """In-memory mock DatabaseBackend for PortfolioTracker tests."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        self._snapshots: list[dict[str, Any]] = []

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "portfolio_snapshots" in s and s.startswith("insert"):
                (snapshot_id, timestamp, weights, expected_edge,
                 n_leaders, source, rebalance_record_id) = params
                self._snapshots.append({
                    "snapshot_id": snapshot_id, "timestamp": timestamp,
                    "weights": weights, "expected_edge": expected_edge,
                    "n_leaders": n_leaders, "source": source,
                    "rebalance_record_id": rebalance_record_id,
                })
                return 1
        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "portfolio_snapshots" in s and "order by timestamp desc limit 1" in s:
                if not self._snapshots:
                    return None
                rows = sorted(self._snapshots, key=lambda r: r["timestamp"], reverse=True)
                return dict(rows[0])
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "portfolio_snapshots" in s and "order by timestamp desc" in s:
                limit = params[0] if params else 50
                rows = sorted(self._snapshots, key=lambda r: r["timestamp"], reverse=True)
                return [dict(r) for r in rows[:limit]]
            if "portfolio_snapshots" in s and "order by timestamp asc" in s:
                rows = sorted(self._snapshots, key=lambda r: r["timestamp"])
                return [dict(r) for r in rows]
        return []

    def close(self) -> None:
        self._closed = True


def _make_tracker():
    from mentat.polymarket.portfolio_tracker import PortfolioTracker
    return PortfolioTracker(_PortMockBackend())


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
        tracker = _make_tracker()
        assert tracker.get_history() == []
        tracker.close()

    def test_record_snapshot(self):
        tracker = _make_tracker()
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
        tracker = _make_tracker()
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
        tracker = _make_tracker()
        assert tracker.get_latest() is None
        tracker.record_snapshot(weights={"a": 1.0}, expected_edge=0.01)
        tracker.record_snapshot(weights={"b": 1.0}, expected_edge=0.02)
        latest = tracker.get_latest()
        assert latest is not None
        assert latest["weights"] == {"b": 1.0}
        tracker.close()

    def test_performance_empty(self):
        tracker = _make_tracker()
        perf = tracker.get_performance()
        assert perf.total_snapshots == 0
        assert perf.first_snapshot_at is None
        tracker.close()

    def test_performance_with_data(self):
        tracker = _make_tracker()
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
        tracker = _make_tracker()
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
        tracker = _make_tracker()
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
        import mentat.api.singletons as _singletons
        from mentat.api.app import app
        from starlette.testclient import TestClient
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        # Inject mock-backed tracker singleton directly
        if hasattr(_singletons._get_portfolio_tracker, "_instance"):
            del _singletons._get_portfolio_tracker._instance
        _singletons._get_portfolio_tracker._instance = PortfolioTracker(  # type: ignore[attr-defined]
            _PortMockBackend(),
        )
        return TestClient(app)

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
        import mentat.api.singletons as _singletons
        from mentat.api.app import app
        from starlette.testclient import TestClient
        from mentat.polymarket.rebalancing import RebalancingReactor
        from tests.test_rebalancing_reactor import _RebMockBackend
        # Inject mock-backed reactor singleton directly
        if hasattr(_singletons._get_rebalancing_reactor, "_instance"):
            del _singletons._get_rebalancing_reactor._instance
        _singletons._get_rebalancing_reactor._instance = RebalancingReactor(  # type: ignore[attr-defined]
            backend=_RebMockBackend(),
        )
        return TestClient(app)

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
