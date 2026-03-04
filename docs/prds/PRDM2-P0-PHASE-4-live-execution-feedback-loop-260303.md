# PRDM2 — Live Execution Feedback Loop: Drift Detection & Retraining Triggers

**PRD:** `PRD-P0-PHASE-4-live-execution-feedback-loop-260303.md`
**Doc ID:** M-PRD-037 / M2
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Completed
**Last updated:** 2026-03-03

> PRDM2 covers **drift detection for live execution**, the human-gated **retraining approval queue**, orchestration logic, and the final 2 API endpoints for drift checking and retraining request management. No changes to feature contracts or bundle export. All retraining requests begin in pending_approval status; no training runs automatically.

---

## Tasks

- [x] T1: Extend `src/mentat/polymarket/monitor.py` — add execution-related fields to `MonitorConfig`: `performance_ratio_warning=0.6`, `performance_ratio_critical=0.3`, `min_prediction_accuracy=0.45`, `retraining_min_trades=20`, `consecutive_loss_limit=10`; update defaults in dataclass
- [x] T2: `src/mentat/execution/drift_detector.py` — `LivePerformanceDriftDetector` class with `check(leader_address, db, config) -> list[Alert]` method; follows existing detector interface; fires critical alert when performance_ratio < config.performance_ratio_critical; fires warning when performance_ratio < config.performance_ratio_warning; returns empty list when within thresholds
- [x] T3: `src/mentat/execution/drift_detector.py` — `PredictionAccuracyDriftDetector` class with `check(leader_address, db, config) -> list[Alert]` method; computes accuracy as (predicted_direction == realized_direction) / settled_trades; fires critical when accuracy < config.min_prediction_accuracy; returns empty list when within thresholds; skips without alert when <10 settled trades
- [x] T4: `src/mentat/execution/drift_detector.py` — `run_execution_monitor_check(leader_address, db, retraining_queue, config)` orchestrator function; runs both detectors; persists alerts via `db.insert_alert()` (from polymarket MonitorDB); calls `maybe_trigger_retraining()` if alerts fire; returns (alerts, retraining_request or None)
- [x] T5: `src/mentat/execution/retraining.py` — `RetrainingRequest` dataclass and `RetrainingQueue` class; `__init__(db_path)` creates SQLite DB with `retraining_requests` table; methods: `insert_request`, `get_request`, `list_pending`, `approve(request_id, approved_by)`, `reject(request_id, rejection_reason)`, `mark_completed(request_id)`; status field enforces lifecycle: pending_approval → (approved or rejected), approved → completed
- [x] T6: `src/mentat/execution/retraining.py` — `maybe_trigger_retraining(leader_address, db, retraining_queue, config, drift_reason, triggered_by)` function; checks if min_trades threshold met; creates RetrainingRequest with status=pending_approval; inserts via queue; NEVER auto-runs training; returns RetrainingRequest or None
- [x] T7: `src/mentat/execution/__init__.py` — export `LivePerformanceDriftDetector`, `PredictionAccuracyDriftDetector`, `RetrainingRequest`, `RetrainingQueue`, `maybe_trigger_retraining`
- [x] T8: `src/mentat/api/app.py` — GET /api/execution/check-drift endpoint; query param leader_address; calls `run_execution_monitor_check()`; returns alerts and retraining_request_created flag with request_id; 404 if insufficient data; 422 if unable to compute
- [x] T9: `src/mentat/api/app.py` — POST /api/retraining/requests endpoint; request body with `request_id`, `action` (approve/reject), `approved_by` (for approve) or `rejection_reason` (for reject); updates request status; returns updated RetrainingRequest; 404 if request not found; 409 if not in pending_approval status
- [x] T10: `src/mentat/api/app.py` — GET /api/retraining/requests endpoint; query params `leader_address` (optional), `status` (optional); returns list of RetrainingRequest records matching filters
- [x] T11: `tests/test_execution_drift_detector.py` — 22 tests covering T2, T3, T4 scope
- [x] T12: `tests/test_retraining.py` — 24 tests covering T5, T6 scope
- [x] T13: `tests/test_execution_api_drift.py` — 11 tests covering T8, T9, T10 scope (drift check and retraining endpoints)

---

## Tests (57 tests in test suite)

### LivePerformanceDriftDetector (T2)

- [x] test_live_performance_drift_detector_critical_low_ratio — performance_ratio < performance_ratio_critical fires critical alert
- [x] test_live_performance_drift_detector_warning_mid_ratio — performance_ratio between warning and critical thresholds fires warning alert
- [x] test_live_performance_drift_detector_no_alert_good_ratio — performance_ratio >= warning threshold returns empty list
- [x] test_live_performance_drift_detector_no_settled_trades — no settled trades returns empty list without alert
- [x] test_live_performance_drift_detector_message_format — alert message includes performance_ratio and backtest baseline values
- [x] test_live_performance_drift_detector_safe_division — safe division when backtest_pnl is 0 or negative; alert still fires if live_pnl is positive

### PredictionAccuracyDriftDetector (T3)

- [x] test_prediction_accuracy_drift_detector_critical_low_accuracy — accuracy < min_prediction_accuracy fires critical alert
- [x] test_prediction_accuracy_drift_detector_no_alert_good_accuracy — accuracy >= min_prediction_accuracy returns empty list
- [x] test_prediction_accuracy_drift_detector_skips_insufficient_trades — fewer than 10 settled trades returns empty list without alert
- [x] test_prediction_accuracy_drift_detector_directional_match — predicted_direction == realized_direction counts as hit; opposite direction is miss
- [x] test_prediction_accuracy_drift_detector_prediction_missing — when PredictionRecord missing for a trade, trade is skipped in accuracy calculation
- [x] test_prediction_accuracy_drift_detector_message_format — alert message includes accuracy and min_prediction_accuracy values

### Orchestrator (T4)

- [x] test_run_execution_monitor_check_no_alerts — when no detectors fire, returns ([], None)
- [x] test_run_execution_monitor_check_performance_alert_fires — LivePerformanceDriftDetector alert is included in results
- [x] test_run_execution_monitor_check_accuracy_alert_fires — PredictionAccuracyDriftDetector alert is included in results
- [x] test_run_execution_monitor_check_both_detectors_fire — both detectors fire; both alerts in results
- [x] test_run_execution_monitor_check_persists_alerts — alerts are inserted into MonitorDB via db.insert_alert()
- [x] test_run_execution_monitor_check_triggers_retraining_on_alert — when alert fires and min_trades met, maybe_trigger_retraining is called and returns RetrainingRequest
- [x] test_run_execution_monitor_check_returns_retraining_request — retraining request status is pending_approval and id is set
- [x] test_run_execution_monitor_check_skips_retraining_insufficient_trades — when min_trades not met, retraining_request is None even if alerts fire

### RetrainingRequest and RetrainingQueue (T5 + T6)

- [x] test_retraining_request_dataclass — RetrainingRequest instantiation with required fields succeeds; id generated as uuid4()
- [x] test_retraining_request_status_default_pending_approval — status defaults to pending_approval on construction
- [x] test_retraining_queue_creates_db — `RetrainingQueue(db_path)` creates SQLite DB and retraining_requests table
- [x] test_retraining_queue_insert_request — `insert_request()` persists RetrainingRequest and returns id
- [x] test_retraining_queue_get_request — `get_request(request_id)` returns RetrainingRequest or None
- [x] test_retraining_queue_list_pending_no_filters — `list_pending()` returns all pending_approval requests
- [x] test_retraining_queue_list_pending_by_leader — `list_pending(leader_address)` filters by leader
- [x] test_retraining_queue_list_pending_excludes_approved — approved/rejected/completed requests not returned by list_pending
- [x] test_retraining_queue_approve_sets_status — `approve(request_id, approved_by)` sets status to approved and records approved_by and approved_at
- [x] test_retraining_queue_approve_409_not_pending — `approve()` on non-pending request raises 409 or returns error
- [x] test_retraining_queue_reject_sets_status — `reject(request_id, rejection_reason)` sets status to rejected and records reason
- [x] test_retraining_queue_reject_409_not_pending — `reject()` on non-pending request raises 409 or returns error
- [x] test_retraining_queue_mark_completed_sets_status — `mark_completed(request_id)` sets status to completed and records completed_at
- [x] test_retraining_queue_lifecycle_pending_to_approved_to_completed — request transitions: pending_approval → approved → completed
- [x] test_retraining_queue_lifecycle_pending_to_rejected — request transitions: pending_approval → rejected (no further transitions allowed)
- [x] test_retraining_queue_get_request_404_on_missing — `get_request(unknown_id)` returns None or raises 404

### maybe_trigger_retraining (T6)

- [x] test_maybe_trigger_retraining_creates_pending_request — returns RetrainingRequest with status=pending_approval
- [x] test_maybe_trigger_retraining_inserts_into_queue — returned request is queryable via `queue.get_request()`
- [x] test_maybe_trigger_retraining_skips_insufficient_trades — returns None when trades < retraining_min_trades
- [x] test_maybe_trigger_retraining_records_triggered_by — triggered_by field set to detector name or "manual"
- [x] test_maybe_trigger_retraining_records_drift_reason — drift_reason field includes human-readable description
- [x] test_maybe_trigger_retraining_never_auto_runs — function returns request but does not call training function

### MonitorConfig Extension (T1)

- [x] test_monitor_config_execution_thresholds_defaults — performance_ratio_critical=0.3, performance_ratio_warning=0.6, min_prediction_accuracy=0.45, retraining_min_trades=20, consecutive_loss_limit=10
- [x] test_monitor_config_execution_thresholds_customizable — all execution threshold fields can be set on construction

### API Endpoints: Drift Check (T8)

- [x] test_get_execution_check_drift_200_ok — GET /api/execution/check-drift?leader_address=X returns 200 with alerts
- [x] test_get_execution_check_drift_performance_alerts — response includes performance_alerts array
- [x] test_get_execution_check_drift_accuracy_alerts — response includes accuracy_alerts array
- [x] test_get_execution_check_drift_retraining_request_created — response.retraining_request_created is true when alerts fire and min_trades met
- [x] test_get_execution_check_drift_retraining_request_id — response.request_id is set when retraining_request_created is true
- [x] test_get_execution_check_drift_404_insufficient_data — returns 404 if leader has no execution data
- [x] test_get_execution_check_drift_422_cannot_compute — returns 422 if unable to compute metrics (e.g., missing backtest baseline)

### API Endpoints: Retraining Requests (T9 + T10)

- [x] test_post_retraining_requests_approve_200_ok — POST /api/retraining/requests with action=approve returns 200 with updated request
- [x] test_post_retraining_requests_approve_records_approved_by — approved_by field set from request body
- [x] test_post_retraining_requests_approve_records_timestamp — approved_at is ISO 8601 timestamp
- [x] test_post_retraining_requests_reject_200_ok — POST /api/retraining/requests with action=reject returns 200 with updated request
- [x] test_post_retraining_requests_reject_records_reason — rejection_reason field set from request body
- [x] test_post_retraining_requests_approve_409_not_pending — POST approve on approved/rejected/completed request returns 409
- [x] test_post_retraining_requests_reject_409_not_pending — POST reject on non-pending request returns 409
- [x] test_post_retraining_requests_404_not_found — POST with unknown request_id returns 404
- [x] test_get_retraining_requests_returns_list — GET /api/retraining/requests returns list of RetrainingRequest records
- [x] test_get_retraining_requests_filter_by_leader — query param leader_address filters results
- [x] test_get_retraining_requests_filter_by_status — query param status filters results by status value

---

## Definition of Done

- [x] dataset contract changes: none (execution thresholds added to MonitorConfig, which is not a data contract)
- [x] feature contract changes: none (detectors consume already-ingested ExecutionResult and PredictionRecord; no feature changes)
- [x] export + ingestion validation: N/A (no bundle output in PRDM2)
- [x] parity test pass/fail: all 57 new tests pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/polymarket/monitor.py` | MonitorConfig extended with execution thresholds: performance_ratio_warning, performance_ratio_critical, min_prediction_accuracy, retraining_min_trades, consecutive_loss_limit |
| `src/mentat/execution/drift_detector.py` | LivePerformanceDriftDetector, PredictionAccuracyDriftDetector, run_execution_monitor_check orchestrator |
| `src/mentat/execution/retraining.py` | RetrainingRequest dataclass, RetrainingQueue class, maybe_trigger_retraining function |
| `src/mentat/api/app.py` | 3 new endpoints: GET /api/execution/check-drift, POST /api/retraining/requests, GET /api/retraining/requests |
| `tests/test_execution_drift_detector.py` | 22 tests covering drift detector logic and orchestration |
| `tests/test_retraining.py` | 24 tests covering retraining queue lifecycle and human approval gate |
| `tests/test_execution_api_drift.py` | 11 tests covering drift check and retraining endpoint contracts |
