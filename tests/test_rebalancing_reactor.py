# Tests for rebalancing reactor.

from __future__ import annotations

import json
import time

import pytest


class TestRebalanceConfig:
    def test_defaults(self):
        from mentat.polymarket.rebalancing import RebalanceConfig
        cfg = RebalanceConfig()
        assert cfg.cooldown_seconds == 300.0
        assert cfg.enabled is True
        assert cfg.auto_execute is False
        assert cfg.min_weight_shift == 0.05


class TestRebalanceRecord:
    def test_to_dict(self):
        from mentat.polymarket.rebalancing import RebalanceRecord
        record = RebalanceRecord(
            record_id="r1", trigger="regime_change",
            trigger_event_id="e1", timestamp="2026-03-15T00:00:00Z",
            executed=True, skipped_reason=None,
            old_weights={"a": 0.5, "b": 0.5},
            new_weights={"a": 0.7, "b": 0.3},
            weight_shift=0.4,
        )
        d = record.to_dict()
        assert d["trigger"] == "regime_change"
        assert d["executed"] is True
        assert d["weight_shift"] == 0.4


class TestRebalancingReactor:
    def test_init(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        reactor = RebalancingReactor()
        status = reactor.get_status()
        assert status["running"] is False
        assert status["enabled"] is True
        assert status["total_triggered"] == 0

    def test_configure(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        reactor = RebalancingReactor()
        status = reactor.configure(cooldown_seconds=60.0, auto_execute=True)
        assert status["cooldown_seconds"] == 60.0
        assert status["auto_execute"] is True

    def test_empty_history(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        reactor = RebalancingReactor()
        history = reactor.get_history()
        assert history == []

    def test_weight_shift_calculation(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        shift = RebalancingReactor._compute_weight_shift(
            {"a": 0.5, "b": 0.5},
            {"a": 0.7, "b": 0.3},
        )
        assert abs(shift - 0.4) < 1e-6

    def test_weight_shift_new_leader(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        shift = RebalancingReactor._compute_weight_shift(
            {"a": 0.5, "b": 0.5},
            {"a": 0.4, "b": 0.4, "c": 0.2},
        )
        assert abs(shift - 0.4) < 1e-6

    def test_weight_shift_removed_leader(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        shift = RebalancingReactor._compute_weight_shift(
            {"a": 0.5, "b": 0.3, "c": 0.2},
            {"a": 0.6, "b": 0.4},
        )
        assert shift > 0

    def test_weight_shift_identical(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        shift = RebalancingReactor._compute_weight_shift(
            {"a": 0.5, "b": 0.5},
            {"a": 0.5, "b": 0.5},
        )
        assert shift == 0.0

    def test_evaluate_rebalance_records_to_db(self):
        from mentat.polymarket.rebalancing import RebalancingReactor, RebalanceConfig
        reactor = RebalancingReactor(
            config=RebalanceConfig(cooldown_seconds=0, enabled=True),
        )
        reactor._evaluate_rebalance("manual", "test-event-1")
        history = reactor.get_history()
        assert len(history) == 1
        assert history[0]["trigger"] == "manual"
        assert history[0]["trigger_event_id"] == "test-event-1"
        reactor.close()

    def test_cooldown_skips(self):
        from mentat.polymarket.rebalancing import RebalancingReactor, RebalanceConfig
        reactor = RebalancingReactor(
            config=RebalanceConfig(cooldown_seconds=300, enabled=True),
        )
        reactor._evaluate_rebalance("manual", "e1")
        reactor._evaluate_rebalance("manual", "e2")  # should be skipped
        assert reactor._total_triggered == 1
        assert reactor._total_skipped == 1
        history = reactor.get_history()
        assert len(history) == 1  # only first recorded
        reactor.close()

    def test_disabled_reactor_skips(self):
        from mentat.polymarket.rebalancing import RebalancingReactor, RebalanceConfig
        reactor = RebalancingReactor(
            config=RebalanceConfig(enabled=False),
        )
        reactor._evaluate_rebalance("manual", "e1")
        assert reactor._total_triggered == 0
        reactor.close()

    def test_auto_execute_false_sets_skipped_reason(self):
        from mentat.polymarket.rebalancing import RebalancingReactor, RebalanceConfig
        reactor = RebalancingReactor(
            config=RebalanceConfig(cooldown_seconds=0, auto_execute=False),
        )
        reactor._evaluate_rebalance("drift_alert", "e1")
        history = reactor.get_history()
        assert len(history) == 1
        assert history[0]["executed"] is False
        assert "auto_execute disabled" in history[0]["skipped_reason"]
        reactor.close()

    def test_close_is_safe(self):
        from mentat.polymarket.rebalancing import RebalancingReactor
        reactor = RebalancingReactor()
        reactor.close()  # should not raise
        reactor.close()  # double close safe


class TestRebalancingAPI:
    @pytest.fixture
    def client(self):
        import os
        import sys
        os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")
        os.environ["MENTAT_REBALANCE_DB"] = ":memory:"
        import mentat.api.app  # noqa: F401
        mod = sys.modules["mentat.api.app"]
        from starlette.testclient import TestClient
        # Reset singleton
        if hasattr(mod._get_rebalancing_reactor, "_instance"):
            del mod._get_rebalancing_reactor._instance
        return TestClient(mod.app)

    def test_status_endpoint(self, client):
        resp = client.get("/api/rebalancing/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "running" in data
        assert "enabled" in data
        assert "cooldown_seconds" in data

    def test_history_empty(self, client):
        resp = client.get("/api/rebalancing/history")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_configure_endpoint(self, client):
        resp = client.post(
            "/api/rebalancing/configure",
            json={"cooldown_seconds": 60.0, "enabled": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["cooldown_seconds"] == 60.0
        assert data["enabled"] is False

    def test_configure_partial(self, client):
        resp = client.post(
            "/api/rebalancing/configure",
            json={"auto_execute": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["auto_execute"] is True
        assert data["enabled"] is True  # unchanged default
