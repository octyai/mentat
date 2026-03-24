# Tests for rebalancing reactor.

from __future__ import annotations

import json
import threading
import time
from typing import Any

import pytest


# ---------------------------------------------------------------------------
# Stateful mock backend for RebalancingReactor tests
# ---------------------------------------------------------------------------


class _RebMockBackend:
    """In-memory mock DatabaseBackend for RebalancingReactor tests."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        self._history: list[dict[str, Any]] = []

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
            if "rebalance_history" in s and s.startswith("insert"):
                (record_id, trigger, trigger_event_id, timestamp,
                 executed, skipped_reason, old_weights, new_weights, weight_shift) = params
                self._history.append({
                    "record_id": record_id, "trigger": trigger,
                    "trigger_event_id": trigger_event_id, "timestamp": timestamp,
                    "executed": executed, "skipped_reason": skipped_reason,
                    "old_weights": old_weights, "new_weights": new_weights,
                    "weight_shift": weight_shift,
                })
                return 1
        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "rebalance_history" in s:
                rows = sorted(self._history, key=lambda r: r["timestamp"], reverse=True)
                if "where trigger" in s:
                    # params: (trigger_type, limit, offset)
                    trigger_filter, limit, offset = params[0], params[1], params[2]
                    rows = [r for r in rows if r["trigger"] == trigger_filter]
                else:
                    # params: (limit, offset)
                    limit = params[0] if len(params) > 0 else 50
                    offset = params[1] if len(params) > 1 else 0
                return [dict(r) for r in rows[offset: offset + limit]]
        return []

    def close(self) -> None:
        self._closed = True


def _make_reactor(**kwargs):
    from mentat.polymarket.rebalancing import RebalancingReactor
    return RebalancingReactor(backend=_RebMockBackend(), **kwargs)


class TestRebalanceConfig:
    def test_defaults(self):
        from mentat.polymarket.rebalancing import RebalanceConfig
        cfg = RebalanceConfig()
        assert cfg.cooldown_seconds == 300.0
        assert cfg.enabled is True
        assert cfg.auto_execute is False
        assert cfg.min_weight_shift == 0.05
        assert cfg.dedup_window_seconds == 60.0
        assert "settled_trade_pnl_ticks" in cfg.trigger_thresholds
        assert "new_leader_min_confidence" in cfg.trigger_thresholds
        assert "drift_alert_quality_delta" in cfg.trigger_thresholds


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
        reactor = _make_reactor()
        status = reactor.get_status()
        assert status["running"] is False
        assert status["enabled"] is True
        assert status["total_triggered"] == 0

    def test_configure(self):
        reactor = _make_reactor()
        status = reactor.configure(cooldown_seconds=60.0, auto_execute=True)
        assert status["cooldown_seconds"] == 60.0
        assert status["auto_execute"] is True

    def test_empty_history(self):
        reactor = _make_reactor()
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
        from mentat.polymarket.rebalancing import RebalanceConfig
        reactor = _make_reactor(config=RebalanceConfig(cooldown_seconds=0, enabled=True))
        reactor._evaluate_rebalance("manual", "test-event-1")
        history = reactor.get_history()
        assert len(history) == 1
        assert history[0]["trigger"] == "manual"
        assert history[0]["trigger_event_id"] == "test-event-1"
        reactor.close()

    def test_cooldown_skips(self):
        from mentat.polymarket.rebalancing import RebalanceConfig
        reactor = _make_reactor(config=RebalanceConfig(cooldown_seconds=300, enabled=True))
        reactor._evaluate_rebalance("manual", "e1")
        reactor._evaluate_rebalance("manual", "e2")  # should be skipped
        assert reactor._total_triggered == 1
        assert reactor._total_skipped == 1
        history = reactor.get_history()
        assert len(history) == 1  # only first recorded
        reactor.close()

    def test_disabled_reactor_skips(self):
        from mentat.polymarket.rebalancing import RebalanceConfig
        reactor = _make_reactor(config=RebalanceConfig(enabled=False))
        reactor._evaluate_rebalance("manual", "e1")
        assert reactor._total_triggered == 0
        reactor.close()

    def test_auto_execute_false_sets_skipped_reason(self):
        from mentat.polymarket.rebalancing import RebalanceConfig
        reactor = _make_reactor(config=RebalanceConfig(cooldown_seconds=0, auto_execute=False))
        reactor._evaluate_rebalance("drift_alert", "e1")
        history = reactor.get_history()
        assert len(history) == 1
        assert history[0]["executed"] is False
        assert "auto_execute disabled" in history[0]["skipped_reason"]
        reactor.close()

    def test_close_is_safe(self):
        reactor = _make_reactor()
        reactor.close()  # should not raise
        reactor.close()  # double close safe


class TestRebalancingAPI:
    @pytest.fixture
    def client(self):
        import mentat.api.singletons as _singletons
        from mentat.api.app import app
        from starlette.testclient import TestClient
        from mentat.polymarket.rebalancing import RebalancingReactor
        # Inject a mock-backed reactor singleton directly, bypassing _get_shared_backend
        if hasattr(_singletons._get_rebalancing_reactor, "_instance"):
            del _singletons._get_rebalancing_reactor._instance
        _singletons._get_rebalancing_reactor._instance = RebalancingReactor(  # type: ignore[attr-defined]
            backend=_RebMockBackend(),
        )
        return TestClient(app)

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


# ---------------------------------------------------------------------------
# Helpers shared across new gap-fix tests
# ---------------------------------------------------------------------------

def _make_fake_event(event_type, event_id: str = "e-test", data: dict | None = None):
    """Return a minimal fake event object matching the EventBus interface."""
    class _FakeEvent:
        pass

    ev = _FakeEvent()
    ev.event_type = event_type
    ev.event_id = event_id
    ev.data = data or {}
    return ev


# ---------------------------------------------------------------------------
# Gap 2: Trigger deduplication
# ---------------------------------------------------------------------------

class TestTriggerDeduplication:
    def test_dedup_skips_duplicate_trigger(self):
        """Same trigger type within dedup_window_seconds is skipped."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(cooldown_seconds=0, dedup_window_seconds=60.0)
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev1 = _make_fake_event(EventType.CRANK_REGIME_CHANGED, "e1")
        ev2 = _make_fake_event(EventType.CRANK_REGIME_CHANGED, "e2")

        reactor._handle_event(ev1)
        reactor._handle_event(ev2)  # same trigger type within 60 s — must be deduped

        history = reactor.get_history()
        assert len(history) == 1, "second identical trigger should have been deduplicated"
        reactor.close()

    def test_dedup_allows_different_trigger_types(self):
        """Different trigger types are not subject to each other's dedup window."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(cooldown_seconds=0, dedup_window_seconds=60.0)
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev_regime = _make_fake_event(EventType.CRANK_REGIME_CHANGED, "e1")
        ev_wallet = _make_fake_event(EventType.CRANK_WALLET_INTEL, "e2")

        reactor._handle_event(ev_regime)
        reactor._handle_event(ev_wallet)  # different trigger type — must pass through

        history = reactor.get_history()
        assert len(history) == 2, "different trigger types should both be recorded"
        reactor.close()


# ---------------------------------------------------------------------------
# Gap 3: Trigger threshold filtering
# ---------------------------------------------------------------------------

class TestTriggerThresholds:
    def test_trigger_threshold_filters_low_pnl(self):
        """TRADE_SETTLED with pnl_ticks below threshold is filtered."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(
            cooldown_seconds=0,
            dedup_window_seconds=0,
            trigger_thresholds={"settled_trade_pnl_ticks": 1.0},
        )
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev = _make_fake_event(EventType.TRADE_SETTLED, "e1", {"pnl_ticks": 0.5})
        reactor._handle_event(ev)

        assert reactor.get_history() == [], "low pnl_ticks should be filtered out"
        reactor.close()

    def test_trigger_threshold_passes_high_pnl(self):
        """TRADE_SETTLED with pnl_ticks above threshold reaches evaluate."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(
            cooldown_seconds=0,
            dedup_window_seconds=0,
            trigger_thresholds={"settled_trade_pnl_ticks": 1.0},
        )
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev = _make_fake_event(EventType.TRADE_SETTLED, "e1", {"pnl_ticks": 3.0})
        reactor._handle_event(ev)

        history = reactor.get_history()
        assert len(history) == 1, "high pnl_ticks should pass through to evaluate"
        reactor.close()

    def test_trigger_threshold_filters_low_confidence(self):
        """LEADER_DISCOVERED with confidence below threshold is filtered."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(
            cooldown_seconds=0,
            dedup_window_seconds=0,
            trigger_thresholds={"new_leader_min_confidence": 0.75},
        )
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev = _make_fake_event(EventType.LEADER_DISCOVERED, "e1", {"confidence": 0.5})
        reactor._handle_event(ev)

        assert reactor.get_history() == [], "low confidence should be filtered out"
        reactor.close()

    def test_trigger_threshold_filters_low_quality_delta(self):
        """DRIFT_ALERT with quality_delta below threshold is filtered."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(
            cooldown_seconds=0,
            dedup_window_seconds=0,
            trigger_thresholds={"drift_alert_quality_delta": 0.10},
        )
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev = _make_fake_event(EventType.DRIFT_ALERT, "e1", {"quality_delta": 0.02})
        reactor._handle_event(ev)

        assert reactor.get_history() == [], "low quality_delta should be filtered out"
        reactor.close()

    def test_regime_change_always_passes(self):
        """CRANK_REGIME_CHANGED has no threshold and always reaches evaluate."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.event_bus import EventType

        cfg = RebalanceConfig(cooldown_seconds=0, dedup_window_seconds=0)
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)

        ev = _make_fake_event(EventType.CRANK_REGIME_CHANGED, "e1", {})
        reactor._handle_event(ev)

        assert len(reactor.get_history()) == 1
        reactor.close()


# ---------------------------------------------------------------------------
# Gap 4: Duration histogram and weight-delta gauge
# ---------------------------------------------------------------------------

class TestPrometheusMetrics:
    def _histogram_samples(self, histogram) -> dict[str, float]:
        """Collect named sample values from a Histogram via the public collect() API."""
        out: dict[str, float] = {}
        for metric in histogram.collect():
            for sample in metric.samples:
                out[sample.name] = sample.value
        return out

    def test_duration_histogram_observed(self):
        """REBALANCE_DURATION_MS receives at least one observation after evaluate."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.prometheus import REBALANCE_DURATION_MS

        before = self._histogram_samples(REBALANCE_DURATION_MS)
        before_sum = before.get("mentat_rebalance_duration_ms_sum", 0.0)
        before_count = before.get("mentat_rebalance_duration_ms_count", 0.0)

        cfg = RebalanceConfig(cooldown_seconds=0)
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)
        reactor._evaluate_rebalance("manual", "evt-duration-test")
        reactor.close()

        after = self._histogram_samples(REBALANCE_DURATION_MS)
        after_sum = after.get("mentat_rebalance_duration_ms_sum", 0.0)
        after_count = after.get("mentat_rebalance_duration_ms_count", 0.0)

        assert after_sum >= before_sum, "histogram sum must not decrease"
        assert after_count == before_count + 1, "histogram count must increment by 1"

    def test_weight_delta_gauge_set(self):
        """REBALANCE_WEIGHT_DELTA_AVG is set (to a non-negative value) after evaluate."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        from mentat.api.prometheus import REBALANCE_WEIGHT_DELTA_AVG

        cfg = RebalanceConfig(cooldown_seconds=0)
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)
        reactor._evaluate_rebalance("manual", "evt-gauge-test")
        reactor.close()

        value = REBALANCE_WEIGHT_DELTA_AVG._value.get()  # type: ignore[attr-defined]
        assert value >= 0.0


# ---------------------------------------------------------------------------
# Gap 5: History endpoint filtering and offset
# ---------------------------------------------------------------------------

class TestHistoryFiltering:
    def _make_reactor_with_records(self):
        """Create a reactor with pre-seeded history records."""
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor
        cfg = RebalanceConfig(cooldown_seconds=0, dedup_window_seconds=0)
        reactor = RebalancingReactor(backend=_RebMockBackend(), config=cfg)
        # Insert two different trigger types manually via _evaluate_rebalance
        reactor._evaluate_rebalance("regime_change", "e-r1")
        reactor._evaluate_rebalance("drift_alert", "e-d1")
        reactor._evaluate_rebalance("regime_change", "e-r2")
        return reactor

    def test_history_with_trigger_type_filter(self):
        """get_history(trigger_type=...) returns only matching rows."""
        reactor = self._make_reactor_with_records()
        regime_rows = reactor.get_history(trigger_type="regime_change")
        assert all(r["trigger"] == "regime_change" for r in regime_rows)
        assert len(regime_rows) == 2

        drift_rows = reactor.get_history(trigger_type="drift_alert")
        assert len(drift_rows) == 1
        reactor.close()

    def test_history_with_offset(self):
        """get_history(offset=...) skips the specified number of rows."""
        reactor = self._make_reactor_with_records()
        all_rows = reactor.get_history(limit=10)
        assert len(all_rows) == 3

        offset_rows = reactor.get_history(limit=10, offset=1)
        assert len(offset_rows) == 2
        # The first row in offset_rows should be the second row overall
        assert offset_rows[0]["trigger_event_id"] == all_rows[1]["trigger_event_id"]
        reactor.close()

    def test_history_api_trigger_type_param(self):
        """GET /api/rebalancing/history?trigger_type=... returns filtered results."""
        import mentat.api.singletons as _singletons
        from mentat.api.app import app
        from starlette.testclient import TestClient
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor

        backend = _RebMockBackend()
        cfg = RebalanceConfig(cooldown_seconds=0, dedup_window_seconds=0)
        reactor = RebalancingReactor(backend=backend, config=cfg)
        reactor._evaluate_rebalance("regime_change", "e-api-r1")
        reactor._evaluate_rebalance("drift_alert", "e-api-d1")

        if hasattr(_singletons._get_rebalancing_reactor, "_instance"):
            del _singletons._get_rebalancing_reactor._instance
        _singletons._get_rebalancing_reactor._instance = reactor  # type: ignore[attr-defined]

        client = TestClient(app)
        resp = client.get("/api/rebalancing/history?trigger_type=regime_change")
        assert resp.status_code == 200
        data = resp.json()
        assert all(r["trigger"] == "regime_change" for r in data)

    def test_history_api_offset_param(self):
        """GET /api/rebalancing/history?offset=... applies pagination correctly."""
        import mentat.api.singletons as _singletons
        from mentat.api.app import app
        from starlette.testclient import TestClient
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor

        backend = _RebMockBackend()
        cfg = RebalanceConfig(cooldown_seconds=0, dedup_window_seconds=0)
        reactor = RebalancingReactor(backend=backend, config=cfg)
        reactor._evaluate_rebalance("regime_change", "e-pg-1")
        reactor._evaluate_rebalance("drift_alert", "e-pg-2")
        reactor._evaluate_rebalance("trade_settled", "e-pg-3")

        if hasattr(_singletons._get_rebalancing_reactor, "_instance"):
            del _singletons._get_rebalancing_reactor._instance
        _singletons._get_rebalancing_reactor._instance = reactor  # type: ignore[attr-defined]

        client = TestClient(app)
        resp_all = client.get("/api/rebalancing/history?limit=10")
        resp_offset = client.get("/api/rebalancing/history?limit=10&offset=1")
        assert resp_all.status_code == 200
        assert resp_offset.status_code == 200
        all_data = resp_all.json()
        offset_data = resp_offset.json()
        assert len(all_data) == 3
        assert len(offset_data) == 2
        assert offset_data[0]["trigger_event_id"] == all_data[1]["trigger_event_id"]


class TestPortfolioPropagation:
    """When auto_execute=True and rebalance executes, _PORTFOLIO_CURRENT is updated."""

    def test_executed_rebalance_updates_portfolio_current(self):
        """Executed rebalance pushes new weights into _PORTFOLIO_CURRENT."""
        import sys
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor

        # Seed _PORTFOLIO_CURRENT with initial state
        import mentat.api.singletons  # noqa: F401
        mod = sys.modules["mentat.api.singletons"]
        mod._PORTFOLIO_CURRENT = {
            "weights": {"0xA": 0.5, "0xB": 0.5},
            "excluded": [],
        }

        reactor = RebalancingReactor(
            backend=_RebMockBackend(),
            config=RebalanceConfig(
                cooldown_seconds=0, auto_execute=True, min_weight_shift=0.0,
            ),
        )
        # Mock _compute_new_weights since _POLYMARKET_CACHE is empty in tests
        reactor._compute_new_weights = lambda: {"0xA": 0.7, "0xB": 0.3}
        reactor._evaluate_rebalance("manual", "e1")

        # After rebalance, _PORTFOLIO_CURRENT should be updated
        current = mod._PORTFOLIO_CURRENT
        assert "_rebalanced_by" in current
        assert "allocations" in current
        assert "generated_at" in current
        assert current["weights"] == {"0xA": 0.7, "0xB": 0.3}

    def test_skipped_rebalance_does_not_update_portfolio(self):
        """Skipped rebalance (auto_execute=False) does not touch _PORTFOLIO_CURRENT."""
        import sys
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor

        import mentat.api.singletons  # noqa: F401
        mod = sys.modules["mentat.api.singletons"]
        mod._PORTFOLIO_CURRENT = {"weights": {"0xA": 1.0}, "excluded": []}
        original = dict(mod._PORTFOLIO_CURRENT)

        reactor = RebalancingReactor(
            backend=_RebMockBackend(),
            config=RebalanceConfig(cooldown_seconds=0, auto_execute=False),
        )
        reactor._evaluate_rebalance("manual", "e1")

        # Should be unchanged (no _rebalanced_by key)
        assert "_rebalanced_by" not in mod._PORTFOLIO_CURRENT

    def test_allocations_array_has_crank_schema(self):
        """Allocations array matches Crank's LeaderAllocationEntry schema."""
        import sys
        from mentat.polymarket.rebalancing import RebalanceConfig, RebalancingReactor

        import mentat.api.singletons  # noqa: F401
        mod = sys.modules["mentat.api.singletons"]
        mod._PORTFOLIO_CURRENT = {
            "weights": {"0xA": 0.6, "0xB": 0.4},
            "excluded": ["0xC"],
        }
        reactor = RebalancingReactor(
            backend=_RebMockBackend(),
            config=RebalanceConfig(
                cooldown_seconds=0, auto_execute=True, min_weight_shift=0.0,
            ),
        )
        reactor._compute_new_weights = lambda: {"0xA": 0.55, "0xB": 0.45}
        reactor._evaluate_rebalance("manual", "e1")

        current = mod._PORTFOLIO_CURRENT
        assert "allocations" in current
        # Should have 3 entries: 0xA, 0xB (from weights) + 0xC (excluded)
        assert len(current["allocations"]) == 3
        for entry in current["allocations"]:
            assert "address" in entry
            assert "weight" in entry
            assert "excluded" in entry
        # Excluded leader should have weight 0
        excluded_entry = [e for e in current["allocations"] if e["address"] == "0xC"]
        assert len(excluded_entry) == 1
        assert excluded_entry[0]["weight"] == 0.0
        assert excluded_entry[0]["excluded"] is True
