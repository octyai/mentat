# PRDM1 — Structured Alerting Pipeline: Rules Engine & Dispatchers

**PRD:** `PRD-P0-PHASE-12-structured-alerting-pipeline-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers EventBus subscriber for alerting, glob-match alert rules engine, Slack/PagerDuty/webhook dispatchers, and cooldown tracking to prevent alert storms.

---

## Milestone Goal

Transform EventBus events into actionable alerts via configurable rules with glob-match patterns, dispatch to Slack/PagerDuty/webhook channels, and suppress duplicate alerts via per-rule cooldown tracking.

---

## Tasks

- [x] T1: Implement AlertingSubscriber for EventBus
  - Files: `src/mentat/alerting/pipeline.py`
  - Tests: Subscriber receives all EventBus events; routes to rule evaluation
  - Pass/Fail: Pass

- [x] T2: Implement alert rules engine with glob-match patterns
  - Files: `src/mentat/alerting/rules.py`
  - Tests: Glob patterns match event types correctly (exact, wildcard, nested); 10+ pattern test cases
  - Pass/Fail: Pass

- [x] T3: Implement SlackDispatcher
  - Files: `src/mentat/alerting/dispatcher.py`
  - Tests: Formatted message sent to webhook URL; retry on failure
  - Pass/Fail: Pass

- [x] T4: Implement PagerDutyDispatcher
  - Files: `src/mentat/alerting/dispatcher.py`
  - Tests: Incident created via Events API v2; correct severity mapping
  - Pass/Fail: Pass

- [x] T5: Implement WebhookDispatcher
  - Files: `src/mentat/alerting/dispatcher.py`
  - Tests: JSON payload POSTed to configured URL; retry on 5xx
  - Pass/Fail: Pass

- [x] T6: Implement cooldown tracking
  - Files: `src/mentat/alerting/pipeline.py`
  - Tests: Duplicate alerts suppressed within cooldown window; cooldown expires correctly
  - Pass/Fail: Pass

- [x] T7: Expose active cooldown count as Prometheus gauge
  - Files: `src/mentat/alerting/pipeline.py`, `src/mentat/api/prometheus.py`
  - Tests: Gauge reflects current active cooldown count
  - Pass/Fail: Pass

- [x] T8: Unit and integration tests
  - Files: `tests/test_alerting_pipeline.py`
  - Tests: End-to-end: emit event, match rule, dispatch to mock webhook, verify cooldown
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/alerting/pipeline.py` | AlertingSubscriber, cooldown tracking |
| `src/mentat/alerting/rules.py` | Alert rules engine with glob-match |
| `src/mentat/alerting/dispatcher.py` | Slack, PagerDuty, webhook dispatchers |
| `tests/test_alerting_pipeline.py` | Unit and integration tests |
