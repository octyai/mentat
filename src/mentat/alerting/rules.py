"""Alert rules and destination configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4


@dataclass
class AlertDestination:
    """Where to send an alert."""
    destination_type: str  # "slack" | "pagerduty" | "webhook"
    url: str
    headers: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "destination_type": self.destination_type,
            "url": self.url,
            "headers": {k: "***" for k in self.headers},  # redact
        }


@dataclass
class AlertRule:
    """A rule that matches events and dispatches alerts."""
    rule_id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    event_type_pattern: str = ""  # glob-style: "drift.*", "retrain.failed", "*"
    severity_min: str = "info"  # "info" | "warning" | "critical"
    cooldown_seconds: int = 300
    destinations: list[AlertDestination] = field(default_factory=list)
    enabled: bool = True

    def matches(self, event_type: str, severity: str = "warning") -> bool:
        """Check if this rule matches the given event type and severity."""
        if not self.enabled:
            return False
        # Severity ordering
        severity_order = {"info": 0, "warning": 1, "critical": 2}
        event_sev = severity_order.get(severity, 1)
        min_sev = severity_order.get(self.severity_min, 1)
        if event_sev < min_sev:
            return False
        # Pattern matching
        return _glob_match(self.event_type_pattern, event_type)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "event_type_pattern": self.event_type_pattern,
            "severity_min": self.severity_min,
            "cooldown_seconds": self.cooldown_seconds,
            "destinations": [d.to_dict() for d in self.destinations],
            "enabled": self.enabled,
        }


def _glob_match(pattern: str, value: str) -> bool:
    """Simple glob matching: '*' matches everything, 'foo.*' matches 'foo.bar'."""
    if pattern == "*":
        return True
    if "*" not in pattern:
        return pattern == value
    # Simple prefix match: "drift.*" matches "drift.alert"
    prefix = pattern.replace("*", "")
    if pattern.endswith("*"):
        return value.startswith(prefix)
    if pattern.startswith("*"):
        return value.endswith(prefix)
    # Split on *
    parts = pattern.split("*")
    return value.startswith(parts[0]) and value.endswith(parts[-1])


# Default rules
DEFAULT_RULES: list[AlertRule] = [
    AlertRule(
        rule_id="default-drift-critical",
        name="Drift Critical Alert",
        event_type_pattern="drift.*",
        severity_min="critical",
        cooldown_seconds=300,
    ),
    AlertRule(
        rule_id="default-retrain-failed",
        name="Retrain Failed Alert",
        event_type_pattern="retrain.failed",
        severity_min="warning",
        cooldown_seconds=600,
    ),
    AlertRule(
        rule_id="default-scheduler-failed",
        name="Scheduler Failed Alert",
        event_type_pattern="scheduler.job_failed",
        severity_min="warning",
        cooldown_seconds=300,
    ),
]
