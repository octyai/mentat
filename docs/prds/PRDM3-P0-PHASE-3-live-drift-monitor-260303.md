# PRDM3 — Live Drift Monitor: API Integration

**PRD:** `PRD-P0-PHASE-3-live-drift-monitor-260303.md`
**Doc ID:** M-PRD-031 / M3
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Last updated:** 2026-03-03

> PRDM3 covers the **four API endpoints** for the live drift monitor and the **discovery endpoint update**. Depends on PRDM1 (MonitorDB, Alert, MonitorConfig, EdgeDecayDetector, ClassificationDriftDetector) and PRDM2 (QualityTrendDetector, InactivityDetector, run_monitor_check) being complete.

---

## Tasks

- [ ] T1: `GET /api/polymarket/monitors` — query `db.list_configs()`, for each config fetch `db.get_last_check()` and `db.get_alerts(acknowledged=False)` count; return list with `leader_address`, `mode`, `enabled`, `last_check`, `open_alerts`
- [ ] T2: `POST /api/polymarket/monitors/{address}/configure` — validate body against `MonitorConfig` fields; return 404 if no completed Phase 2 analysis exists for address; call `db.upsert_config(config)`; return 200 with stored config
- [ ] T3: `GET /api/polymarket/alerts` — accept query params `leader_address`, `since` (ISO 8601), `acknowledged` (bool), `severity`; call `db.get_alerts(...)` with filters; return list of Alert records as JSON
- [ ] T4: `POST /api/polymarket/monitors/{address}/check` — load config from db (404 if missing); load latest edge data, trades, quality score, and last classification from existing analysis bundles (422 if none found); call `run_monitor_check(...)`; return `{"alerts_fired": N, "alerts": [...], "auto_reanalyze_triggered": bool}`
- [ ] T5: Discovery update — add monitor and alert endpoints to `GET /api/discovery` response (if discovery endpoint exists); add monitor endpoints to API documentation or OpenAPI schema in `app.py`

---

## Checklist

- [ ] dataset contract changes: N/A
- [ ] feature contract changes: N/A
- [ ] export + ingestion validation: N/A (monitor does not write bundles)
- [ ] parity test pass/fail: all 27 tests in `test_monitor.py` continue to pass; full existing test suite runs with 0 regressions; API response shapes verified manually or via `test_api.py` extension

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/api/app.py` | Four new monitor/alert endpoints |
| `tests/test_monitor.py` | No new test count (API smoke tests may be added to `tests/test_api.py` if needed) |

---

## API response contracts

### GET /api/polymarket/monitors

```json
[
  {
    "leader_address": "0xabc...",
    "mode": "alert_only",
    "enabled": true,
    "edge_decay_threshold": 0.5,
    "edge_window_hours": 24,
    "classification_confidence_threshold": 0.6,
    "quality_drop_threshold": 15.0,
    "inactivity_hours": 48,
    "last_check": "2026-03-03T08:00:00Z",
    "open_alerts": 2
  }
]
```

### POST /api/polymarket/monitors/{address}/configure — request body

```json
{
  "mode": "auto_reanalyze",
  "edge_decay_threshold": 0.4,
  "quality_drop_threshold": 20.0,
  "inactivity_hours": 72,
  "enabled": true
}
```

All fields optional; fields not supplied retain their existing values or defaults.

### GET /api/polymarket/alerts — response

```json
[
  {
    "id": "f47ac10b-...",
    "leader_address": "0xabc...",
    "detector": "edge_decay",
    "severity": "warning",
    "message": "Edge survival 0.38 below threshold 0.50 over 24h window",
    "fired_at": "2026-03-03T07:30:00Z",
    "acknowledged": false
  }
]
```

### POST /api/polymarket/monitors/{address}/check — response

```json
{
  "alerts_fired": 1,
  "alerts": [
    {
      "id": "f47ac10b-...",
      "detector": "quality_trend",
      "severity": "warning",
      "message": "Quality score dropped 18.0 points since last analysis"
    }
  ],
  "auto_reanalyze_triggered": false
}
```

---

## Error codes summary

| Endpoint | Code | Condition |
|----------|------|-----------|
| `POST /configure` | 404 | Leader address has no completed Phase 2 analysis bundle |
| `POST /configure` | 400 | Invalid threshold value (e.g., negative, out of range) |
| `POST /check` | 404 | Leader has no MonitorConfig |
| `POST /check` | 422 | Leader has no completed analysis bundle to compare against |
