# Tests for live drift monitor and MonitorDB.
#
# MonitorDB now requires a DatabaseBackend (PostgreSQL).
# Tests use MonitorMockBackend — a stateful in-memory mock that implements
# the full backend protocol for the tables MonitorDB touches:
#   timeseries.quality_history, timeseries.alerts, mentat.analysis_meta

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from mentat.polymarket.monitor import (
    Alert,
    ClassificationDriftDetector,
    EdgeDecayDetector,
    InactivityDetector,
    MonitorConfig,
    QualityTrendDetector,
    run_monitor_check,
)
from mentat.polymarket.monitor_db import MonitorDB


# ---------------------------------------------------------------------------
# MonitorMockBackend
# ---------------------------------------------------------------------------


class MonitorMockBackend:
    """Stateful mock backend for MonitorDB tests.

    Implements the DatabaseBackend protocol in-memory, handling the specific
    SQL patterns used by MonitorDB.
    """

    def __init__(self) -> None:
        self._closed = False
        # timeseries.quality_history rows
        self._quality: list[dict[str, Any]] = []
        # timeseries.alerts rows
        self._alerts: list[dict[str, Any]] = []
        self._next_alert_id = 1
        # mentat.analysis_meta rows (keyed by address)
        self._analysis_meta: dict[str, dict[str, Any]] = {}

    # -- Protocol --

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()

        if "quality_history" in s and s.startswith("insert"):
            address, ts, score, grade, components_json = params
            self._quality.append({
                "address": address,
                "timestamp": ts,
                "score": score,
                "grade": grade,
                "components_json": components_json,
            })
            return 1

        if "alerts" in s and "update" in s and "acknowledged" in s:
            # UPDATE timeseries.alerts SET acknowledged = TRUE WHERE id = %s
            alert_id = params[0]
            updated = 0
            for row in self._alerts:
                if row["id"] == alert_id:
                    row["acknowledged"] = True
                    updated += 1
            return updated

        if "analysis_meta" in s and s.startswith("insert"):
            address, last_analyzed_at, primary_family, primary_confidence, mean_edge, n_trades = params
            self._analysis_meta[address] = {
                "address": address,
                "last_analyzed_at": last_analyzed_at,
                "primary_family": primary_family,
                "primary_confidence": primary_confidence,
                "mean_edge": mean_edge,
                "n_trades": n_trades,
            }
            return 1

        return 0

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()

        # INSERT INTO alerts ... RETURNING id
        if "alerts" in s and "insert" in s and "returning" in s:
            address, ts, alert_type, severity, message = params
            alert_id = self._next_alert_id
            self._next_alert_id += 1
            self._alerts.append({
                "id": alert_id,
                "address": address,
                "timestamp": ts,
                "alert_type": alert_type,
                "severity": severity,
                "message": message,
                "acknowledged": False,
            })
            return {"id": alert_id}

        # SELECT from analysis_meta WHERE address = %s
        if "analysis_meta" in s and "where" in s:
            address = params[0]
            return self._analysis_meta.get(address)

        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()

        if "quality_history" in s:
            address = params[0] if params else None
            limit = int(params[1]) if len(params) > 1 else 100
            rows = self._quality
            if address is not None:
                rows = [r for r in rows if r["address"] == address]
            # ORDER BY timestamp DESC
            rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
            return rows[:limit]

        if "alerts" in s and "select" in s:
            rows = list(self._alerts)
            params_list = list(params)
            idx = 0
            if "and address" in s:
                addr_val = params_list[idx]
                rows = [r for r in rows if r["address"] == addr_val]
                idx += 1
            if "and timestamp >=" in s:
                since_val = params_list[idx]
                rows = [r for r in rows if r["timestamp"] >= since_val]
                idx += 1
            # last param is LIMIT
            if idx < len(params_list):
                limit = int(params_list[idx])
            else:
                limit = 100
            rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
            return rows[:limit]

        if "analysis_meta" in s and "where" in s:
            address = params[0]
            meta = self._analysis_meta.get(address)
            return [meta] if meta else []

        return []

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        total = 0
        for p in params_list:
            total += self.execute(sql, p)
        return total

    def execute_script(self, sql: str) -> None:
        if self._closed:
            raise RuntimeError("backend is closed")
        # DDL is no-op in the mock

    def close(self) -> None:
        self._closed = True

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed


def _make_db() -> MonitorDB:
    """Create a MonitorDB backed by MonitorMockBackend."""
    return MonitorDB(MonitorMockBackend())


# ──── MonitorDB: tables ────


def test_db_creates_tables():
    """MonitorDB initialises without error against mock backend."""
    db = _make_db()
    # If __init__ succeeded, the schema DDL was accepted.
    assert db._backend is not None
    db.close()


def test_db_in_memory():
    """MonitorDB backend is the mock (dialect=postgresql)."""
    db = _make_db()
    assert db._backend.dialect == "postgresql"
    db.close()


# ──── MonitorDB: quality CRUD ────


def test_db_record_quality():
    db = _make_db()
    db.record_quality("0xabc", 75.0, "B", {"edge_quality": 80.0}, timestamp="2026-03-03T00:00:00Z")
    history = db.get_quality_history("0xabc")
    assert len(history) == 1
    assert history[0]["score"] == 75.0
    assert history[0]["grade"] == "B"
    assert history[0]["components"]["edge_quality"] == 80.0
    db.close()


def test_db_quality_history_ordering():
    db = _make_db()
    db.record_quality("0xabc", 70.0, "B", {}, timestamp="2026-03-01T00:00:00Z")
    db.record_quality("0xabc", 80.0, "A", {}, timestamp="2026-03-02T00:00:00Z")
    db.record_quality("0xabc", 60.0, "C", {}, timestamp="2026-03-03T00:00:00Z")
    history = db.get_quality_history("0xabc")
    assert len(history) == 3
    # Newest first
    assert history[0]["score"] == 60.0
    assert history[2]["score"] == 70.0
    db.close()


def test_db_quality_history_limit():
    db = _make_db()
    for i in range(10):
        db.record_quality("0xabc", float(i), "C", {}, timestamp=f"2026-03-{i+1:02d}T00:00:00Z")
    history = db.get_quality_history("0xabc", limit=3)
    assert len(history) == 3
    db.close()


# ──── MonitorDB: alert CRUD ────


def test_db_record_alert():
    db = _make_db()
    alert_id = db.record_alert("0xabc", "edge_decay", "warning", "test alert")
    assert alert_id >= 1
    alerts = db.get_alerts(address="0xabc")
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "edge_decay"
    assert alerts[0]["severity"] == "warning"
    assert alerts[0]["acknowledged"] is False
    db.close()


def test_db_acknowledge_alert():
    db = _make_db()
    alert_id = db.record_alert("0xabc", "edge_decay", "warning", "test")
    assert db.acknowledge_alert(alert_id) is True
    alerts = db.get_alerts(address="0xabc")
    assert alerts[0]["acknowledged"] is True
    db.close()


def test_db_acknowledge_nonexistent():
    db = _make_db()
    assert db.acknowledge_alert(9999) is False
    db.close()


def test_db_get_alerts_filter_address():
    db = _make_db()
    db.record_alert("0xabc", "edge_decay", "warning", "a1")
    db.record_alert("0xdef", "quality_drop", "critical", "a2")
    alerts = db.get_alerts(address="0xabc")
    assert len(alerts) == 1
    assert alerts[0]["address"] == "0xabc"
    db.close()


def test_db_get_alerts_filter_since():
    db = _make_db()
    db.record_alert("0xabc", "edge_decay", "warning", "old", timestamp="2026-03-01T00:00:00Z")
    db.record_alert("0xabc", "quality_drop", "info", "new", timestamp="2026-03-03T00:00:00Z")
    alerts = db.get_alerts(since="2026-03-02T00:00:00Z")
    assert len(alerts) == 1
    assert alerts[0]["message"] == "new"
    db.close()


# ──── MonitorDB: analysis meta CRUD ────


def test_db_update_analysis_meta():
    db = _make_db()
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "directional", 0.85, 0.02, 50)
    meta = db.get_analysis_meta("0xabc")
    assert meta is not None
    assert meta["primary_family"] == "directional"
    assert meta["primary_confidence"] == 0.85
    assert meta["mean_edge"] == 0.02
    assert meta["n_trades"] == 50
    db.close()


def test_db_upsert_analysis_meta():
    db = _make_db()
    db.update_analysis_meta("0xabc", "2026-03-01T00:00:00Z", "directional", 0.8, 0.01, 30)
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "breakout", 0.9, 0.03, 60)
    meta = db.get_analysis_meta("0xabc")
    assert meta["primary_family"] == "breakout"
    assert meta["n_trades"] == 60
    db.close()


def test_db_get_analysis_meta_missing():
    db = _make_db()
    meta = db.get_analysis_meta("0xnonexistent")
    assert meta is None
    db.close()


# ──── Dataclasses ────


def test_alert_to_dict():
    alert = Alert(
        address="0xabc",
        alert_type="edge_decay",
        severity="warning",
        message="test",
        timestamp="2026-03-03T00:00:00Z",
    )
    d = alert.to_dict()
    assert d["address"] == "0xabc"
    assert d["alert_type"] == "edge_decay"
    assert d["severity"] == "warning"


def test_monitor_config_to_dict():
    config = MonitorConfig(edge_decay_threshold=0.6, max_inactive_hours=48)
    d = config.to_dict()
    assert d["edge_decay_threshold"] == 0.6
    assert d["max_inactive_hours"] == 48
    assert d["trigger_mode"] == "alert_only"


# ──── EdgeDecayDetector ────


def _make_cache_entry(mean_edge=0.02, favorable_pct=65.0, n_trades=50):
    return {
        "edge_summary": {
            "mean_edge": mean_edge,
            "favorable_pct": favorable_pct,
            "n_trades": n_trades,
            "std_edge": 0.01,
        },
        "leader_classification": {
            "primary_family": "directional",
            "primary_confidence": 0.8,
        },
        "leader_quality": {
            "score": 70.0,
            "grade": "B",
        },
    }


def test_edge_decay_healthy():
    cache = {"0xabc": _make_cache_entry(mean_edge=0.03, favorable_pct=70.0)}
    config = MonitorConfig(edge_decay_threshold=0.5)
    alerts = EdgeDecayDetector().check("0xabc", cache, config)
    assert len(alerts) == 0


def test_edge_decay_warning():
    cache = {"0xabc": _make_cache_entry(mean_edge=0.01, favorable_pct=40.0)}
    config = MonitorConfig(edge_decay_threshold=0.5)
    alerts = EdgeDecayDetector().check("0xabc", cache, config)
    assert len(alerts) == 1
    assert alerts[0].severity == "warning"
    assert alerts[0].alert_type == "edge_decay"


def test_edge_decay_critical():
    cache = {"0xabc": _make_cache_entry(mean_edge=-0.05, favorable_pct=30.0)}
    config = MonitorConfig()
    alerts = EdgeDecayDetector().check("0xabc", cache, config)
    critical = [a for a in alerts if a.severity == "critical"]
    assert len(critical) >= 1


def test_edge_decay_missing_cache():
    cache = {}
    config = MonitorConfig()
    alerts = EdgeDecayDetector().check("0xabc", cache, config)
    assert len(alerts) == 1
    assert alerts[0].severity == "warning"


# ──── ClassificationDriftDetector ────


def test_classification_drift_no_change():
    cache = {"0xabc": _make_cache_entry()}
    db = _make_db()
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "directional", 0.8, 0.02, 50)
    config = MonitorConfig()
    alerts = ClassificationDriftDetector().check("0xabc", cache, db, config)
    assert len(alerts) == 0
    db.close()


def test_classification_drift_family_changed():
    cache = {"0xabc": _make_cache_entry()}
    db = _make_db()
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "breakout", 0.8, 0.02, 50)
    config = MonitorConfig()
    alerts = ClassificationDriftDetector().check("0xabc", cache, db, config)
    family_alerts = [a for a in alerts if "Family changed" in a.message]
    assert len(family_alerts) == 1
    assert family_alerts[0].severity == "warning"
    db.close()


def test_classification_drift_confidence_drop():
    entry = _make_cache_entry()
    entry["leader_classification"]["primary_confidence"] = 0.5
    cache = {"0xabc": entry}
    db = _make_db()
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "directional", 0.85, 0.02, 50)
    config = MonitorConfig(confidence_drop_threshold=0.15)
    alerts = ClassificationDriftDetector().check("0xabc", cache, db, config)
    conf_alerts = [a for a in alerts if "Confidence dropped" in a.message]
    assert len(conf_alerts) == 1
    db.close()


# ──── QualityTrendDetector ────


def test_quality_trend_stable():
    db = _make_db()
    db.record_quality("0xabc", 75.0, "B", {}, timestamp="2026-03-01T00:00:00Z")
    db.record_quality("0xabc", 74.0, "B", {}, timestamp="2026-03-02T00:00:00Z")
    db.record_quality("0xabc", 73.0, "B", {}, timestamp="2026-03-03T00:00:00Z")
    config = MonitorConfig(quality_drop_threshold=15.0)
    alerts = QualityTrendDetector().check("0xabc", db, config)
    assert len(alerts) == 0
    db.close()


def test_quality_trend_drop():
    db = _make_db()
    db.record_quality("0xabc", 80.0, "A", {}, timestamp="2026-03-01T00:00:00Z")
    db.record_quality("0xabc", 60.0, "C", {}, timestamp="2026-03-02T00:00:00Z")
    config = MonitorConfig(quality_drop_threshold=15.0)
    alerts = QualityTrendDetector().check("0xabc", db, config)
    assert len(alerts) == 1
    assert alerts[0].alert_type == "quality_drop"
    db.close()


def test_quality_trend_insufficient_history():
    db = _make_db()
    db.record_quality("0xabc", 80.0, "A", {}, timestamp="2026-03-03T00:00:00Z")
    config = MonitorConfig()
    alerts = QualityTrendDetector().check("0xabc", db, config)
    assert len(alerts) == 0
    db.close()


# ──── InactivityDetector ────


def test_inactivity_recent():
    db = _make_db()
    now = datetime.now(timezone.utc).isoformat()
    db.update_analysis_meta("0xabc", now, "directional", 0.8, 0.02, 50)
    config = MonitorConfig(max_inactive_hours=24)
    alerts = InactivityDetector().check("0xabc", db, config)
    assert len(alerts) == 0
    db.close()


def test_inactivity_stale():
    db = _make_db()
    old = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat()
    db.update_analysis_meta("0xabc", old, "directional", 0.8, 0.02, 50)
    config = MonitorConfig(max_inactive_hours=24)
    alerts = InactivityDetector().check("0xabc", db, config)
    assert len(alerts) == 1
    # 72h > 2x24h -> warning
    assert alerts[0].severity == "warning"
    db.close()


# ──── Integration: run_monitor_check ────


def test_run_monitor_check_records_alerts():
    db = _make_db()
    cache = {"0xabc": _make_cache_entry(mean_edge=-0.05, favorable_pct=20.0)}
    config = MonitorConfig()
    alerts = run_monitor_check("0xabc", db, cache, config)
    assert len(alerts) > 0
    db_alerts = db.get_alerts(address="0xabc")
    assert len(db_alerts) == len(alerts)
    db.close()
