# PRDM1 — Live Drift Monitor: Storage & Core Detectors

**PRD:** `PRD-P0-PHASE-3-live-drift-monitor-260303.md`
**Doc ID:** M-PRD-031 / M1
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Last updated:** 2026-03-03

> PRDM1 covers the **SQLite persistence layer** (`MonitorDB`) with full CRUD, the `Alert` and `MonitorConfig` dataclasses, and the first two drift detectors: `EdgeDecayDetector` and `ClassificationDriftDetector`. No orchestrator, no remaining detectors, no API in this milestone.

---

## Tasks

- [ ] T1: `src/mentat/polymarket/monitor_db.py` — `MonitorDB` class; `__init__(db_path)` creates SQLite DB with WAL mode and schema migrations for all 4 tables: `quality_snapshots`, `alerts`, `monitor_configs`, `last_check`
- [ ] T2: `MonitorDB` CRUD methods — `upsert_config`, `get_config`, `list_configs`, `record_quality_snapshot`, `get_quality_history`, `insert_alert`, `get_alerts`, `acknowledge_alert`, `update_last_check`, `get_last_check`
- [ ] T3: `Alert` and `MonitorConfig` dataclasses in `src/mentat/polymarket/monitor.py` — all fields per PRD spec; `Alert.id` generated as `uuid4()` on construction
- [ ] T4: `EdgeDecayDetector.check(leader_address, edge_timeseries, config, db)` — compute `survival_ratio = recent_edge / baseline_edge`; fire warning at < threshold, critical at <= 0.25; skip without alert when fewer than 5 trades in window; return `list[Alert]`
- [ ] T5: `ClassificationDriftDetector.check(leader_address, current_trades_df, last_classification, config, db)` — call `compute_leader_features` then `classify_leader` on current trades; compare `new_family` to `last_family`; fire critical on family change, warning on confidence drop; return `list[Alert]`
- [ ] T6: `src/mentat/polymarket/__init__.py` — export `MonitorDB`, `MonitorConfig`, `Alert`, `EdgeDecayDetector`, `ClassificationDriftDetector`
- [ ] T7: `tests/test_monitor.py` — 21 tests covering T1–T5 scope

---

## Tests (21 tests in `tests/test_monitor.py`)

### MonitorDB (T1 + T2)

- [ ] test_monitor_db_creates_tables — all 4 tables exist after `MonitorDB.__init__`
- [ ] test_monitor_db_wal_mode — `PRAGMA journal_mode` returns "wal"
- [ ] test_upsert_config_insert — new config persisted and retrievable via `get_config`
- [ ] test_upsert_config_update — second upsert overwrites first
- [ ] test_get_config_none_when_missing — returns None for unknown address
- [ ] test_list_configs_returns_all — all upserted configs returned
- [ ] test_record_quality_snapshot — snapshot persisted and retrievable
- [ ] test_get_quality_history_limit — returns at most `limit` most recent rows
- [ ] test_insert_alert_and_query — alert inserted and returned by `get_alerts`
- [ ] test_get_alerts_filters_by_address — alerts for other address not returned
- [ ] test_get_alerts_filters_by_since_ts — alerts before `since_ts` excluded
- [ ] test_acknowledge_alert — `acknowledged` flips to True after call
- [ ] test_update_and_get_last_check — last_check upserts and retrieves correctly

### Alert and MonitorConfig dataclasses (T3)

- [ ] test_alert_id_generated — Alert.id is a non-empty string when not provided
- [ ] test_monitor_config_defaults — default fields match PRD spec values
- [ ] test_monitor_config_modes — mode accepts "alert_only" and "auto_reanalyze"

### EdgeDecayDetector (T4)

- [ ] test_edge_decay_fires_warning — survival 0.38 with threshold 0.50 produces warning alert
- [ ] test_edge_decay_fires_critical — survival 0.20 (<=0.25) produces critical alert
- [ ] test_edge_decay_no_alert_above_threshold — survival 0.80 returns empty list
- [ ] test_edge_decay_skips_insufficient_trades — fewer than 5 trades in window returns empty list

### ClassificationDriftDetector (T5)

- [ ] test_classification_drift_fires_critical_on_family_change — new family != last family produces critical alert
- [ ] test_classification_drift_fires_warning_on_low_confidence — same family but confidence < threshold produces warning

---

## Definition of Done

- [ ] dataset contract changes: new SQLite schema (not a Parquet or feature contract change; no parity test update required)
- [ ] feature contract changes: ClassificationDriftDetector reuses existing `compute_leader_features` and `classify_leader` — no contract change
- [ ] export + ingestion validation: N/A (no bundle output in PRDM1)
- [ ] parity test pass/fail: all 21 new tests pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/polymarket/monitor_db.py` | MonitorDB class with schema and full CRUD |
| `src/mentat/polymarket/monitor.py` | Alert, MonitorConfig dataclasses; EdgeDecayDetector, ClassificationDriftDetector |
| `tests/test_monitor.py` | 21 tests covering PRDM1 scope |
