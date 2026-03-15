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


# ---------------------------------------------------------------------------
# 6b. _evaluate and _dispatch (unit-level)
# ---------------------------------------------------------------------------

def test_evaluate_increments_events_evaluated():
    """_evaluate increments events_evaluated counter."""
    from mentat.alerting.pipeline import AlertingPipeline
    from types import SimpleNamespace
    p = AlertingPipeline()
    # Remove default rules so nothing dispatches
    for rid in list(p._rules):
        p.remove_rule(rid)
    event = SimpleNamespace(event_type="drift.alert", payload={"severity": "warning"})
    p._evaluate(event)
    assert p.get_stats()["events_evaluated"] == 1
    p._evaluate(event)
    assert p.get_stats()["events_evaluated"] == 2


def test_evaluate_dispatches_matching_rule():
    """_evaluate dispatches when a rule matches."""
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule
    from types import SimpleNamespace
    p = AlertingPipeline()
    # Clear defaults, add one catch-all with no destinations (no-op dispatch)
    for rid in list(p._rules):
        p.remove_rule(rid)
    p.add_rule(AlertRule(rule_id="test-all", event_type_pattern="*", severity_min="info", cooldown_seconds=0))
    event = SimpleNamespace(event_type="drift.alert", payload={"severity": "warning"})
    p._evaluate(event)
    assert p.get_stats()["alerts_dispatched"] == 1


def test_evaluate_suppresses_during_cooldown():
    """_evaluate suppresses alerts during cooldown period."""
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule
    from types import SimpleNamespace
    p = AlertingPipeline()
    for rid in list(p._rules):
        p.remove_rule(rid)
    p.add_rule(AlertRule(rule_id="cd", event_type_pattern="*", severity_min="info", cooldown_seconds=9999))
    event = SimpleNamespace(event_type="test", payload={"severity": "warning"})
    p._evaluate(event)
    assert p.get_stats()["alerts_dispatched"] == 1
    p._evaluate(event)
    assert p.get_stats()["alerts_suppressed"] == 1
    assert p.get_stats()["alerts_dispatched"] == 1  # still 1


def test_evaluate_non_matching_rule_does_not_dispatch():
    """_evaluate skips rules that don't match."""
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule
    from types import SimpleNamespace
    p = AlertingPipeline()
    for rid in list(p._rules):
        p.remove_rule(rid)
    p.add_rule(AlertRule(rule_id="only-retrain", event_type_pattern="retrain.*", severity_min="info", cooldown_seconds=0))
    event = SimpleNamespace(event_type="drift.alert", payload={"severity": "critical"})
    p._evaluate(event)
    assert p.get_stats()["alerts_dispatched"] == 0


def test_evaluate_event_type_enum_value():
    """_evaluate handles event_type as enum with .value attribute."""
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule
    from types import SimpleNamespace
    p = AlertingPipeline()
    for rid in list(p._rules):
        p.remove_rule(rid)
    p.add_rule(AlertRule(rule_id="t", event_type_pattern="drift.*", severity_min="info", cooldown_seconds=0))
    enum_type = SimpleNamespace(value="drift.alert")
    event = SimpleNamespace(event_type=enum_type, payload={"severity": "warning"})
    p._evaluate(event)
    assert p.get_stats()["alerts_dispatched"] == 1


def test_dispatch_with_mock_destination():
    """_dispatch with a webhook destination calls dispatch_alert."""
    from unittest.mock import patch
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule, AlertDestination
    p = AlertingPipeline()
    dest = AlertDestination(destination_type="webhook", url="http://localhost:1/test")
    rule = AlertRule(rule_id="d", event_type_pattern="*", destinations=[dest], cooldown_seconds=0)
    with patch("mentat.alerting.pipeline.dispatch_alert", return_value=True) as mock_dispatch:
        p._dispatch(rule, "test.event", {"key": "val"})
        mock_dispatch.assert_called_once_with(dest, "test.event", {"key": "val"}, "")


def test_dispatch_failure_increments_counter():
    """_dispatch increments dispatch_failures on failure."""
    from unittest.mock import patch
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.alerting.rules import AlertRule, AlertDestination
    p = AlertingPipeline()
    dest = AlertDestination(destination_type="webhook", url="http://localhost:1/test")
    rule = AlertRule(rule_id="f", event_type_pattern="*", destinations=[dest], cooldown_seconds=0)
    with patch("mentat.alerting.pipeline.dispatch_alert", return_value=False):
        p._dispatch(rule, "test.event", {})
    assert p.get_stats()["dispatch_failures"] == 1


# ---------------------------------------------------------------------------
# 6c. Dispatcher formatting
# ---------------------------------------------------------------------------

def test_slack_message_format():
    """_send_slack builds correct body format."""
    from unittest.mock import patch
    from mentat.alerting.dispatcher import _send_slack
    from mentat.alerting.rules import AlertDestination
    dest = AlertDestination(destination_type="slack", url="http://localhost:1/slack")
    with patch("mentat.alerting.dispatcher._http_post", return_value=True) as mock_post:
        result = _send_slack(dest, "drift.alert", {"severity": "critical"}, "Drift Rule")
        assert result is True
        body = mock_post.call_args[0][1]
        assert "Mentat Alert" in body["text"]
        assert "drift.alert" in body["text"]


def test_pagerduty_message_format():
    """_send_pagerduty builds correct PagerDuty Events v2 body."""
    from unittest.mock import patch
    from mentat.alerting.dispatcher import _send_pagerduty
    from mentat.alerting.rules import AlertDestination
    dest = AlertDestination(destination_type="pagerduty", url="http://localhost:1/pd", headers={"routing_key": "abc123"})
    with patch("mentat.alerting.dispatcher._http_post", return_value=True) as mock_post:
        result = _send_pagerduty(dest, "retrain.failed", {"severity": "warning"}, "Retrain Rule")
        assert result is True
        body = mock_post.call_args[0][1]
        assert body["routing_key"] == "abc123"
        assert body["event_action"] == "trigger"
        assert body["payload"]["source"] == "mentat-api"


def test_webhook_message_format():
    """_send_webhook includes source, rule_name, event_type, payload."""
    from unittest.mock import patch
    from mentat.alerting.dispatcher import _send_webhook
    from mentat.alerting.rules import AlertDestination
    dest = AlertDestination(destination_type="webhook", url="http://localhost:1/wh")
    with patch("mentat.alerting.dispatcher._http_post", return_value=True) as mock_post:
        _send_webhook(dest, "test.event", {"data": 1}, "My Rule")
        body = mock_post.call_args[0][1]
        assert body["source"] == "mentat"
        assert body["rule_name"] == "My Rule"
        assert body["event_type"] == "test.event"
        assert body["payload"] == {"data": 1}


def test_glob_match_middle_wildcard():
    """_glob_match handles pattern with wildcard in middle."""
    from mentat.alerting.rules import _glob_match
    assert _glob_match("drift*alert", "drift.alert") is True
    assert _glob_match("drift*alert", "retrain.alert") is False


def test_glob_match_leading_wildcard():
    """_glob_match handles pattern with leading wildcard."""
    from mentat.alerting.rules import _glob_match
    assert _glob_match("*.failed", "retrain.failed") is True
    assert _glob_match("*.failed", "retrain.ok") is False


def test_alert_destination_to_dict_redacts_headers():
    """AlertDestination.to_dict redacts header values."""
    from mentat.alerting.rules import AlertDestination
    dest = AlertDestination(destination_type="slack", url="http://slack.example", headers={"Authorization": "Bearer secret"})
    d = dest.to_dict()
    assert d["headers"]["Authorization"] == "***"


def test_alert_rule_to_dict():
    """AlertRule.to_dict returns expected fields."""
    from mentat.alerting.rules import AlertRule
    rule = AlertRule(rule_id="r1", name="Test Rule", event_type_pattern="drift.*", cooldown_seconds=60)
    d = rule.to_dict()
    assert d["rule_id"] == "r1"
    assert d["name"] == "Test Rule"
    assert d["event_type_pattern"] == "drift.*"
    assert d["cooldown_seconds"] == 60
    assert d["enabled"] is True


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
