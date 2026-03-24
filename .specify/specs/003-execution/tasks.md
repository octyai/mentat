# Tasks: 003-execution

## Review Backfilled Spec

- [ ] **TASK-003-001**: Review generated user stories for accuracy — confirm all 10 stories reflect intended behavior, not just current implementation.
- [ ] **TASK-003-002**: Verify attribution balance invariant tests cover all edge cases (zero PnL, negative PnL, zero fees, missing fair_value, regime mismatch combinations).
- [ ] **TASK-003-003**: Verify requirements match intended behavior — particularly FR-061 (no auto-retraining) and FR-071 (optional auto-promote). Confirm these are deliberate choices, not implementation gaps.
- [ ] **TASK-003-004**: Review on-chain fee bridge requirements (FR-030 through FR-035) — confirm USDC 6-decimal scale is correct for all venues, confirm zero-fee handling is intended behavior.
- [ ] **TASK-003-005**: Remove any implementation notes that don't belong in spec long-term.
- [ ] **TASK-003-006**: Mark spec status as "Draft" or "Approved" after review.

## Identified Gaps (from backfill analysis)

- [ ] **TASK-003-010**: **Missing test coverage for retrain_executor.py** — no dedicated test file found. The executor pipeline (6-stage progress, validation thresholds, rate limiting) has no unit tests. Priority: P0 (this module executes retraining on real models).
- [ ] **TASK-003-011**: **Missing test coverage for promoter.py** — no dedicated test file found. Champion/challenger evaluation, auto-promote logic, rollback, and governance persistence have no unit tests. Priority: P1.
- [ ] **TASK-003-012**: **Missing test coverage for snapshot_aggregator.py** — no dedicated test file found. Rolling window stats, trend detection, and significance thresholds have no unit tests. Priority: P2.
- [ ] **TASK-003-013**: **Drift detector thresholds not configurable via env vars** — critical (0.3) and warning (0.6) thresholds are hardcoded in LivePerformanceDriftDetector, unlike retraining thresholds which are env-configurable. Consider adding `MENTAT_DRIFT_CRITICAL_RATIO` and `MENTAT_DRIFT_WARNING_RATIO`.
- [ ] **TASK-003-014**: **Retraining state machine has no timeout** — an approved request that hangs in `preparing` or `training` stage has no timeout mechanism. Consider adding `MENTAT_RETRAIN_TIMEOUT_SECONDS` with a default of 3600.
- [ ] **TASK-003-015**: **Attribution API has no pagination** — GET `/api/execution/attribution/portfolio` and leader endpoints return all results. For large datasets, this could be problematic.
- [ ] **TASK-003-016**: **No rate-limiting on trade ingest endpoint** — POST `/api/execution/trades` has no rate limit. Crank could flood the endpoint during high-volume periods.

## Cross-Spec Dependencies

- [ ] **TASK-003-020**: Coordinate ExecutionResult schema changes with Crank — any field additions/renames require cross-repo contract update (see API_CONTRACT.md).
- [ ] **TASK-003-021**: Wire promotion decisions into governance decision gate (deferred to Spec 002 Phase 3 / governance module spec).
