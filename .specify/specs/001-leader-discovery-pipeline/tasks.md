# Tasks: Leader Discovery Pipeline

**Spec**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

## Review Backfilled Spec

- [ ] Review generated user stories for accuracy against actual operator workflows
- [ ] Verify requirements match intended behavior (not just current behavior)
- [ ] Remove implementation notes that don't belong in spec long-term
- [ ] Add any missing requirements discovered during review
- [ ] Mark spec status as "Draft" or "Approved"

## Gap Assessment (from Known Gaps)

Priority order based on operational impact:

### P0 - Leader Activity Liveness (Gap #1, #2, #7)

- [ ] **TASK-001**: Add `last_trade_at` (TIMESTAMPTZ) and `trades_last_1h` (INT) columns to `mentat.discovered_leaders`
- [ ] **TASK-002**: Extend `DiscoveryCandidate` dataclass with `last_trade_at: str | None` and `recent_trade_count: int`
- [ ] **TASK-003**: Wire crawler to populate activity fields during each scan
- [ ] **TASK-004**: Add `min_recency_hours` query param to `GET /api/discovery/candidates` (filter candidates by last_trade_at)
- [ ] **TASK-005**: Add `active_only=true` query param that filters out leaders with 0 trades in last hour
- [ ] **TASK-006**: Add `status` enum column ("active" / "inactive" / "demoted") to `mentat.discovered_leaders`
- [ ] **TASK-007**: Scheduler job or scan post-hook that marks leaders with no trades in last 4h as "inactive"

### P0 - Automatic Demotion (Gap #3, #10)

- [ ] **TASK-008**: Implement quality score time-decay: score degrades by N% per hour of inactivity after a grace period
- [ ] **TASK-009**: Demote recommendation from "strong_copy"/"copy" to "monitor" when inactive > configurable threshold
- [ ] **TASK-010**: Emit `LEADER_DEMOTED` event type when demotion occurs
- [ ] **TASK-011**: Tests for demotion logic (time-based quality decay, recommendation downgrade)

### P1 - Background Reputation Decay (Gap #4)

- [ ] **TASK-012**: Add scheduler job `reputation_decay` that runs every 30m
- [ ] **TASK-013**: For each tracked leader with no observation in > N hours, inject a synthetic low-quality observation to decay their score
- [ ] **TASK-014**: Tests for background decay behavior

### P1 - Lifecycle Events (Gap #5)

- [ ] **TASK-015**: Add EventType members: `LEADER_INACTIVE`, `LEADER_DEMOTED`, `LEADER_REACTIVATED`
- [ ] **TASK-016**: Emit lifecycle events from demotion/reactivation logic
- [ ] **TASK-017**: Update EVENT_AUDIT_MAP in governance bridge
- [ ] **TASK-018**: Update event count assertions in test_event_bus.py and test_sse.py

### P1 - Staleness Threshold (Gap #6)

- [ ] **TASK-019**: Make staleness threshold configurable (env var `MENTAT_LEADER_STALE_HOURS`, default 4)
- [ ] **TASK-020**: Reduce default from 48h to 4h
- [ ] **TASK-021**: Add `stale_count` gauge to Prometheus (Gap #8)

### P2 - Activity Metrics (Gap #8)

- [ ] **TASK-022**: Add Prometheus gauges: `mentat_leaders_active_total`, `mentat_leaders_inactive_total`, `mentat_leaders_stale_total`
- [ ] **TASK-023**: Update gauges on each discovery scan

### P2 - Migration Scan Enablement (Gap #9)

- [ ] **TASK-024**: Evaluate whether migration scan should be enabled by default
- [ ] **TASK-025**: Add migration scan health metrics (scans completed, aliases found, RPC errors)

## Test Coverage Gaps

- [ ] **TASK-030**: Add integration test for full pipeline: discover -> score -> reputation -> migrate
- [ ] **TASK-031**: Add test for pipeline resilience when DB is unavailable mid-scan
- [ ] **TASK-032**: Add test for concurrent scan prevention (lock behavior)
- [ ] **TASK-033**: Add test for migration scan with mocked RPC responses
- [ ] **TASK-034**: Add test for fleet detection with cycle prevention
