"""Tests for structured alerting pipeline (M-PRD-108)."""

from __future__ import annotations

import time


# ---------------------------------------------------------------------------
# 1. AlertRule matches()
# ---------------------------------------------------------------------------

def test_alert_rule_matches_exact():
    """AlertRule matches exact event type."""
    from mentat.alerting.rules import AlertRule
    rule = AlertRule(event_type_pattern="drift.alert", severity_min="warning")
    assert rule.matches("drift.alert", "warning") is True
    assert rule.matches("drift.alert", "critical") is True
    assert rule.matches("retrain.failed", "warning") is False


def test_alert_rule_matches_glob():
    """AlertRule matches glob pattern."""
    from mentat.alerting.rules import AlertRule
    rule = AlertRule(event_type_pattern="drift.*", severity_min="info")
    assert rule.matches("drift.alert", "info") is True
    assert rule.matches("drift.critical", "warning") is True
    assert rule.matches("retrain.failed", "info") is False


def test_alert_rule_matches_wildcard():
    """AlertRule '*' matches everything."""
    from mentat.alerting.rules import AlertRule
    rule = AlertRule(event_type_pattern="*")
    assert rule.matches("anything.here", "info") is True


def test_alert_rule_severity_filter():
    """AlertRule filters by minimum severity."""
    from mentat.alerting.rules import AlertRule
    rule = AlertRule(event_type_pattern="*", severity_min="critical")
    assert rule.matches("drift.alert", "warning") is False
    assert rule.matches("drift.alert", "critical") is True


def test_alert_rule_disabled():
    """Disabled rule never matches."""
    from mentat.alerting.rules import AlertRule
    rule = AlertRule(event_type_pattern="*", enabled=False)
    assert rule.matches("drift.alert", "critical") is False


# ---------------------------------------------------------------------------
# 2. Default rules
# ---------------------------------------------------------------------------

def test_default_rules_exist():
    """Three default rules are defined."""
    from mentat.alerting.rules import DEFAULT_RULES
    assert len(DEFAULT_RULES) == 3
    ids = {r.rule_id for r in DEFAULT_RULES}
    assert "default-drift-critical" in ids
    assert "default-retrain-failed" in ids
    assert "default-scheduler-failed" in ids


# ---------------------------------------------------------------------------
# 3. AlertingPipeline CRUD
# ---------------------------------------------------------------------------

def test_pipeline_crud():
    """Pipeline add/remove/list rules."""
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule
    p = AlertingPipeline()
    # Defaults loaded
    initial = len(p.list_rules())
    assert initial == 3
    # Add
    p.add_rule(AlertRule(rule_id="test-1", name="Test", event_type_pattern="*"))
    assert len(p.list_rules()) == initial + 1
    # Remove
    assert p.remove_rule("test-1") is True
    assert p.remove_rule("test-1") is False
    assert len(p.list_rules()) == initial


# ---------------------------------------------------------------------------
# 4. Pipeline stats
# ---------------------------------------------------------------------------

def test_pipeline_stats():
    """Pipeline stats returns expected fields."""
    from mentat.alerting.pipeline import AlertingPipeline
    p = AlertingPipeline()
    stats = p.get_stats()
    assert "events_evaluated" in stats
    assert "alerts_dispatched" in stats
    assert "running" in stats


# ---------------------------------------------------------------------------
# 5. Cooldown tracking
# ---------------------------------------------------------------------------

def test_pipeline_cooldown():
    """Pipeline respects cooldown."""
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule
    p = AlertingPipeline()
    rule = AlertRule(rule_id="cd-test", event_type_pattern="*", cooldown_seconds=9999)
    p.add_rule(rule)
    # First dispatch should work
    assert p._is_cooled_down(rule) is True
    # Simulate dispatch
    p._cooldowns["cd-test"] = time.monotonic()
    # Should be in cooldown now
    assert p._is_cooled_down(rule) is False


# ---------------------------------------------------------------------------
# 6. Dispatcher (unit test with mock server would be complex, test interface)
# ---------------------------------------------------------------------------

def test_dispatch_alert_returns_false_on_bad_url():
    """dispatch_alert returns False for unreachable URL."""
    from mentat.alerting.dispatcher import dispatch_alert
    from mentat.alerting.rules import AlertDestination
    dest = AlertDestination(destination_type="webhook", url="http://localhost:1/nonexistent")
    result = dispatch_alert(dest, "test.event", {"key": "value"}, "Test Rule")
    assert result is False


# ---------------------------------------------------------------------------
# 7. API endpoints
# ---------------------------------------------------------------------------


def test_alerting_api_rules_disabled():
    """GET /api/alerting/rules returns empty when alerting disabled."""
    from mentat.api.event_bus import reset_event_bus, init_event_bus
    reset_event_bus()
    init_event_bus()
    from mentat.api.app import app
    from starlette.testclient import TestClient
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/alerting/rules")
    assert resp.status_code == 200
    data = resp.json()
    assert data["enabled"] is False
    reset_event_bus()


def test_alerting_api_stats():
    """GET /api/alerting/stats works when disabled."""
    from mentat.api.event_bus import reset_event_bus, init_event_bus
    reset_event_bus()
    init_event_bus()
    from mentat.api.app import app
    from starlette.testclient import TestClient
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/alerting/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["enabled"] is False
    reset_event_bus()
