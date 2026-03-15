# PRD — Structured Alerting Pipeline

**Doc ID:** M-PRD-108
**Priority:** P0
**Phase scope:** Phase 12 — Track A (Observability)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a structured alerting pipeline with EventBus subscriber, configurable alert rules (glob-match patterns on event types), multiple dispatchers (Slack webhook, PagerDuty, generic webhook), and cooldown tracking to prevent alert storms.

---

## Context

Phase 11 established the EventBus for internal event routing. Phase 12 extends this with a production-grade alerting pipeline that transforms events into actionable alerts. The `src/mentat/alerting/` module already contains `pipeline.py`, `rules.py`, and `dispatcher.py`. This PRD formalizes the alert rule engine, dispatcher abstraction, and cooldown mechanism.

---

## Phase Scope

1. **EventBus subscriber:** Register an AlertingSubscriber that listens to all EventBus events and evaluates them against alert rules
2. **Alert rules engine:** Support glob-match patterns on event_type (e.g., `model.promotion.*`, `drift.detected.*`); rules define severity (info/warning/critical), channels, and message templates
3. **Dispatchers:** Implement SlackDispatcher (webhook URL), PagerDutyDispatcher (integration key), and WebhookDispatcher (generic POST) with retry on failure
4. **Cooldown tracking:** Per-rule cooldown with configurable duration; suppress duplicate alerts within cooldown window; track active cooldowns as Prometheus gauge

---

## Non-goals

- No UI for rule management (config-file driven)
- No email dispatcher (Phase 13+)
- No alert aggregation or correlation

---

## Interfaces / Contracts

**Alert rule schema:**

| Field | Type | Description |
|-------|------|-------------|
| name | str | Unique rule identifier |
| pattern | str | Glob pattern for event_type matching |
| severity | str | info, warning, critical |
| channels | list[str] | Dispatcher targets (slack, pagerduty, webhook) |
| cooldown_seconds | int | Minimum seconds between alerts for this rule |
| message_template | str | Python format string with event fields |

**Dispatcher interface:**

```python
class AlertDispatcher(Protocol):
    async def dispatch(self, alert: Alert) -> bool: ...
```

---

## Acceptance Criteria

- AlertingSubscriber receives events from EventBus and evaluates rules
- Glob-match patterns correctly match event types (exact, wildcard, nested)
- SlackDispatcher sends formatted message to webhook URL
- PagerDutyDispatcher creates incident via Events API v2
- WebhookDispatcher POSTs JSON payload to configured URL
- Cooldown suppresses duplicate alerts within window
- Prometheus gauge tracks active cooldown count
- Unit tests for rule matching (10+ patterns), dispatcher formatting, cooldown logic
- Integration test: emit event, verify alert dispatched to mock webhook

---

## Risks

| Risk | Mitigation |
|------|------------|
| Alert storms if cooldown too short | Default 300s cooldown; configurable per rule |
| Dispatcher failures block event processing | Async dispatch with timeout; log and continue on failure |
| Glob patterns too permissive, catch unintended events | Lint rules at startup; warn on overly broad patterns |

---

## Cross-Repo Work Items

- `[repo: mentat]` Alerting pipeline in src/mentat/alerting/ (pipeline.py, rules.py, dispatcher.py)
- `[repo: mentat]` EventBus subscriber registration in src/mentat/api/event_bus.py
