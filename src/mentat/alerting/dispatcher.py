"""Alert dispatch to external destinations (Slack, PagerDuty, webhook)."""

from __future__ import annotations

import json
import logging
import urllib.request
import urllib.error
from typing import Any

from mentat.alerting.rules import AlertDestination

logger = logging.getLogger(__name__)


def dispatch_alert(
    destination: AlertDestination,
    event_type: str,
    payload: dict[str, Any],
    rule_name: str = "",
) -> bool:
    """Send an alert to a destination. Returns True on success."""
    try:
        if destination.destination_type == "slack":
            return _send_slack(destination, event_type, payload, rule_name)
        elif destination.destination_type == "pagerduty":
            return _send_pagerduty(destination, event_type, payload, rule_name)
        else:
            return _send_webhook(destination, event_type, payload, rule_name)
    except Exception as e:
        logger.warning("alert dispatch failed to %s: %s", destination.destination_type, e)
        return False


def _send_slack(
    dest: AlertDestination,
    event_type: str,
    payload: dict[str, Any],
    rule_name: str,
) -> bool:
    """Send Slack webhook message."""
    body = {
        "text": f"🚨 *Mentat Alert: {rule_name}*\nEvent: `{event_type}`\n```{json.dumps(payload, default=str, indent=2)[:1000]}```",
    }
    return _http_post(dest.url, body, dest.headers)


def _send_pagerduty(
    dest: AlertDestination,
    event_type: str,
    payload: dict[str, Any],
    rule_name: str,
) -> bool:
    """Send PagerDuty Events API v2 trigger."""
    body = {
        "routing_key": dest.headers.get("routing_key", ""),
        "event_action": "trigger",
        "payload": {
            "summary": f"Mentat: {rule_name} — {event_type}",
            "severity": payload.get("severity", "warning"),
            "source": "mentat-api",
            "custom_details": payload,
        },
    }
    return _http_post(dest.url, body, dest.headers)


def _send_webhook(
    dest: AlertDestination,
    event_type: str,
    payload: dict[str, Any],
    rule_name: str,
) -> bool:
    """Send generic webhook POST."""
    body = {
        "source": "mentat",
        "rule_name": rule_name,
        "event_type": event_type,
        "payload": payload,
    }
    return _http_post(dest.url, body, dest.headers)


def _http_post(url: str, body: dict, headers: dict[str, str] | None = None) -> bool:
    """POST JSON to URL. Returns True on 2xx."""
    data = json.dumps(body, default=str).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as e:
        logger.warning("alert HTTP error %d to %s", e.code, url)
        return False
    except Exception as e:
        logger.warning("alert request failed to %s: %s", url, e)
        return False
