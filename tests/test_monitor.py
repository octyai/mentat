# Tests for live drift monitor and MonitorDB.

from __future__ import annotations

from datetime import datetime, timedelta, timezone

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


# ──── MonitorDB: tables ────

def test_db_creates_tables():
    db = MonitorDB(":memory:")
    # Check tables exist by querying sqlite_master
    rows = db._conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = [r["name"] for r in rows]
    assert "quality_history" in names
    assert "alerts" in names
    assert "analysis_meta" in names
    db.close()


def test_db_in_memory():
    db = MonitorDB(":memory:")
    assert db._db_path == ":memory:"
    db.close()


# ──── MonitorDB: quality CRUD ────

def test_db_record_quality():
    db = MonitorDB(":memory:")
    db.record_quality("0xabc", 75.0, "B", {"edge_quality": 80.0}, timestamp="2026-03-03T00:00:00Z")
    history = db.get_quality_history("0xabc")
    assert len(history) == 1
    assert history[0]["score"] == 75.0
    assert history[0]["grade"] == "B"
    assert history[0]["components"]["edge_quality"] == 80.0
    db.close()


def test_db_quality_history_ordering():
    db = MonitorDB(":memory:")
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
    db = MonitorDB(":memory:")
    for i in range(10):
        db.record_quality("0xabc", float(i), "C", {}, timestamp=f"2026-03-{i+1:02d}T00:00:00Z")
    history = db.get_quality_history("0xabc", limit=3)
    assert len(history) == 3
    db.close()


# ──── MonitorDB: alert CRUD ────

def test_db_record_alert():
    db = MonitorDB(":memory:")
    alert_id = db.record_alert("0xabc", "edge_decay", "warning", "test alert")
    assert alert_id >= 1
    alerts = db.get_alerts(address="0xabc")
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "edge_decay"
    assert alerts[0]["severity"] == "warning"
    assert alerts[0]["acknowledged"] is False
    db.close()


def test_db_acknowledge_alert():
    db = MonitorDB(":memory:")
    alert_id = db.record_alert("0xabc", "edge_decay", "warning", "test")
    assert db.acknowledge_alert(alert_id) is True
    alerts = db.get_alerts(address="0xabc")
    assert alerts[0]["acknowledged"] is True
    db.close()


def test_db_acknowledge_nonexistent():
    db = MonitorDB(":memory:")
    assert db.acknowledge_alert(9999) is False
    db.close()


def test_db_get_alerts_filter_address():
    db = MonitorDB(":memory:")
    db.record_alert("0xabc", "edge_decay", "warning", "a1")
    db.record_alert("0xdef", "quality_drop", "critical", "a2")
    alerts = db.get_alerts(address="0xabc")
    assert len(alerts) == 1
    assert alerts[0]["address"] == "0xabc"
    db.close()


def test_db_get_alerts_filter_since():
    db = MonitorDB(":memory:")
    db.record_alert("0xabc", "edge_decay", "warning", "old", timestamp="2026-03-01T00:00:00Z")
    db.record_alert("0xabc", "quality_drop", "info", "new", timestamp="2026-03-03T00:00:00Z")
    alerts = db.get_alerts(since="2026-03-02T00:00:00Z")
    assert len(alerts) == 1
    assert alerts[0]["message"] == "new"
    db.close()


# ──── MonitorDB: analysis meta CRUD ────

def test_db_update_analysis_meta():
    db = MonitorDB(":memory:")
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "directional", 0.85, 0.02, 50)
    meta = db.get_analysis_meta("0xabc")
    assert meta is not None
    assert meta["primary_family"] == "directional"
    assert meta["primary_confidence"] == 0.85
    assert meta["mean_edge"] == 0.02
    assert meta["n_trades"] == 50
    db.close()


def test_db_upsert_analysis_meta():
    db = MonitorDB(":memory:")
    db.update_analysis_meta("0xabc", "2026-03-01T00:00:00Z", "directional", 0.8, 0.01, 30)
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "breakout", 0.9, 0.03, 60)
    meta = db.get_analysis_meta("0xabc")
    assert meta["primary_family"] == "breakout"
    assert meta["n_trades"] == 60
    db.close()


def test_db_get_analysis_meta_missing():
    db = MonitorDB(":memory:")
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
    # Should have critical for negative edge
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
    db = MonitorDB(":memory:")
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "directional", 0.8, 0.02, 50)
    config = MonitorConfig()
    alerts = ClassificationDriftDetector().check("0xabc", cache, db, config)
    assert len(alerts) == 0
    db.close()


def test_classification_drift_family_changed():
    cache = {"0xabc": _make_cache_entry()}
    db = MonitorDB(":memory:")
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
    db = MonitorDB(":memory:")
    db.update_analysis_meta("0xabc", "2026-03-03T00:00:00Z", "directional", 0.85, 0.02, 50)
    config = MonitorConfig(confidence_drop_threshold=0.15)
    alerts = ClassificationDriftDetector().check("0xabc", cache, db, config)
    conf_alerts = [a for a in alerts if "Confidence dropped" in a.message]
    assert len(conf_alerts) == 1
    db.close()


# ──── QualityTrendDetector ────

def test_quality_trend_stable():
    db = MonitorDB(":memory:")
    db.record_quality("0xabc", 75.0, "B", {}, timestamp="2026-03-01T00:00:00Z")
    db.record_quality("0xabc", 74.0, "B", {}, timestamp="2026-03-02T00:00:00Z")
    db.record_quality("0xabc", 73.0, "B", {}, timestamp="2026-03-03T00:00:00Z")
    config = MonitorConfig(quality_drop_threshold=15.0)
    alerts = QualityTrendDetector().check("0xabc", db, config)
    assert len(alerts) == 0
    db.close()


def test_quality_trend_drop():
    db = MonitorDB(":memory:")
    db.record_quality("0xabc", 80.0, "A", {}, timestamp="2026-03-01T00:00:00Z")
    db.record_quality("0xabc", 60.0, "C", {}, timestamp="2026-03-02T00:00:00Z")
    config = MonitorConfig(quality_drop_threshold=15.0)
    alerts = QualityTrendDetector().check("0xabc", db, config)
    assert len(alerts) == 1
    assert alerts[0].alert_type == "quality_drop"
    db.close()


def test_quality_trend_insufficient_history():
    db = MonitorDB(":memory:")
    db.record_quality("0xabc", 80.0, "A", {}, timestamp="2026-03-03T00:00:00Z")
    config = MonitorConfig()
    alerts = QualityTrendDetector().check("0xabc", db, config)
    assert len(alerts) == 0
    db.close()


# ──── InactivityDetector ────

def test_inactivity_recent():
    db = MonitorDB(":memory:")
    now = datetime.now(timezone.utc).isoformat()
    db.update_analysis_meta("0xabc", now, "directional", 0.8, 0.02, 50)
    config = MonitorConfig(max_inactive_hours=24)
    alerts = InactivityDetector().check("0xabc", db, config)
    assert len(alerts) == 0
    db.close()


def test_inactivity_stale():
    db = MonitorDB(":memory:")
    old = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat()
    db.update_analysis_meta("0xabc", old, "directional", 0.8, 0.02, 50)
    config = MonitorConfig(max_inactive_hours=24)
    alerts = InactivityDetector().check("0xabc", db, config)
    assert len(alerts) == 1
    # 72h > 2x24h → warning
    assert alerts[0].severity == "warning"
    db.close()


# ──── Integration: run_monitor_check ────

def test_run_monitor_check_records_alerts():
    db = MonitorDB(":memory:")
    cache = {"0xabc": _make_cache_entry(mean_edge=-0.05, favorable_pct=20.0)}
    config = MonitorConfig()
    alerts = run_monitor_check("0xabc", db, cache, config)
    assert len(alerts) > 0
    # Verify alerts were recorded in DB
    db_alerts = db.get_alerts(address="0xabc")
    assert len(db_alerts) == len(alerts)
    db.close()
