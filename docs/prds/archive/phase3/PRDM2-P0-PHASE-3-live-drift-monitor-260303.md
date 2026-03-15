# PRDM2 — Live Drift Monitor: Remaining Detectors & Orchestrator

**PRD:** `PRD-P0-PHASE-3-live-drift-monitor-260303.md`
**Doc ID:** M-PRD-031 / M2
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Last updated:** 2026-03-03

> PRDM2 covers the remaining two drift detectors (`QualityTrendDetector`, `InactivityDetector`) and the `run_monitor_check` orchestrator that sequences all four detectors, persists alerts, and optionally triggers auto-reanalysis. Depends on PRDM1 (MonitorDB, Alert, MonitorConfig, EdgeDecayDetector, ClassificationDriftDetector) being complete.

---

## Tasks

- [ ] T1: `QualityTrendDetector.check(leader_address, current_score, config, db)` — retrieve latest score from `db.get_quality_history(leader_address, limit=1)`; compute `delta = last_score - current_score`; fire warning when `quality_drop_threshold < delta <= 30`, fire critical when `delta > 30`; return `list[Alert]`; if no history exists, call `db.record_quality_snapshot` and return empty list
- [ ] T2: `InactivityDetector.check(leader_address, latest_trade_ts, config, db)` — compute `hours_since = (datetime.utcnow() - latest_trade_ts).total_seconds() / 3600`; fire warning when `hours_since > config.inactivity_hours`; return `list[Alert]`
- [ ] T3: `run_monitor_check(leader_address, db, edge_timeseries, current_trades_df, current_quality_score, latest_trade_ts, last_classification)` — load `MonitorConfig` from `db.get_config`; run all four detectors; persist each alert via `db.insert_alert`; call `db.update_last_check`; if `config.mode == "auto_reanalyze"` and alerts fired and cooldown not active, POST to `/api/polymarket/analyze`; return `list[Alert]`

---

## Tests (6 tests in `tests/test_monitor.py`, extending PRDM1 file)

- [ ] test_quality_trend_fires_warning — delta of 20 with threshold 15 produces warning alert
- [ ] test_quality_trend_fires_critical — delta of 35 produces critical alert
- [ ] test_quality_trend_no_alert_below_threshold — delta of 10 with threshold 15 returns empty list
- [ ] test_inactivity_fires_warning — 72 hours since last trade with `inactivity_hours=48` produces warning
- [ ] test_inactivity_no_alert_within_window — 24 hours since last trade with `inactivity_hours=48` returns empty list
- [ ] test_run_monitor_check_persists_alerts — alerts returned by orchestrator are queryable from db after the call

---

## Definition of Done

- [ ] dataset contract changes: N/A
- [ ] feature contract changes: N/A (QualityTrendDetector reads persisted scores only; InactivityDetector reads timestamps only)
- [ ] export + ingestion validation: N/A (no bundle output in PRDM2)
- [ ] parity test pass/fail: all 27 total tests in `test_monitor.py` pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/polymarket/monitor.py` | QualityTrendDetector, InactivityDetector, run_monitor_check added |
| `tests/test_monitor.py` | 6 additional tests (27 total) |

---

## Orchestrator sequence

```
run_monitor_check(leader_address, db, ...)
  1. config = db.get_config(leader_address)
     if not config or not config.enabled: return []
  2. alerts = []
  3. alerts += EdgeDecayDetector().check(...)
  4. alerts += ClassificationDriftDetector().check(...)
  5. alerts += QualityTrendDetector().check(...)
  6. alerts += InactivityDetector().check(...)
  7. for alert in alerts: db.insert_alert(alert)
  8. db.update_last_check(leader_address, now, latest_trade_ts)
  9. if config.mode == "auto_reanalyze" and alerts:
       if cooldown not active (last_check.checked_at > 24h ago):
           POST /api/polymarket/analyze  (internal HTTP call)
 10. return alerts
```

Cooldown check uses `db.get_last_check(leader_address)` to determine if a re-analysis was recently triggered.
