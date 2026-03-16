# PRDS — Phase 15 Repo Rollup

**Phase:** 15 — Copy Trading Intelligence: Cross-Venue Portfolio & Automation
**Date:** 2026-03-15
**Status:** Complete

---

## PRDs

| ID | Priority | Track | Description | Status |
|----|----------|-------|-------------|--------|
| M-PRD-125 | P0 | A | [Cross-Venue Portfolio Construction](PRD-P0-PHASE-15-cross-venue-portfolio-260315.md) | Complete |
| M-PRD-126 | P0 | B | [Leader Discovery Pipeline (Automated)](PRD-P0-PHASE-15-leader-discovery-pipeline-260315.md) | Complete |
| M-PRD-127 | P1 | C | [Rebalancing Reactor (Event-Driven)](PRD-P1-PHASE-15-rebalancing-reactor-260315.md) | Complete |

## Milestones

| Milestone | Parent | Tasks | Status |
|-----------|--------|-------|--------|
| [PRDM1 Cross-Venue Portfolio](PRDM1-P0-PHASE-15-cross-venue-portfolio-260315.md) | M-PRD-125 | 10 | Complete |
| [PRDM1 Leader Discovery](PRDM1-P0-PHASE-15-leader-discovery-pipeline-260315.md) | M-PRD-126 | 10 | Complete |
| [PRDM1 Rebalancing Reactor](PRDM1-P1-PHASE-15-rebalancing-reactor-260315.md) | M-PRD-127 | 13 | Complete |

**Totals:** 3 PRDs, 3 milestones, 33 tasks, 43 tests passing.

---

## Dependency Graph

```
Wave 1 (P0 — parallel, no dependencies):
  M-PRD-125 Cross-Venue Portfolio Construction       → Complete ✓
  M-PRD-126 Leader Discovery Pipeline                → Complete ✓

Wave 2 (P1 — after Wave 1):
  M-PRD-127 Rebalancing Reactor (depends on 125, 126) → Complete ✓
```

### Dependency table

| PRD | Depends On | Reason |
|-----|-----------|--------|
| M-PRD-125 | M-PRD-124 (Phase 14) | VenueRegistry, venue adapters, venue capabilities |
| M-PRD-126 | M-PRD-123 (Phase 14), M-PRD-124 (Phase 14) | Reputation engine (auto-init), venue crawlers |
| M-PRD-127 | M-PRD-125, M-PRD-126 | Portfolio builder, LEADER_DISCOVERED events |

---

## Features by Wave

### Wave 1 (Parallel, P0)

Both Wave 1 features are independent and can be implemented in parallel:

- **M-PRD-125 (Cross-Venue Portfolio):** Extends portfolio optimizer to accept leaders from any registered venue with venue-aware normalization, cross-venue constraints, and correlation matrix. Outputs: 2 API endpoints, SQLite persistence, Prometheus gauge.

- **M-PRD-126 (Leader Discovery):** Schedules automated crawlers across venues, deduplicates, auto-initializes reputation, publishes LEADER_DISCOVERED events. Outputs: 3 API endpoints, event bus integration, discovery audit trail.

**Start:** Week 1
**Completion:** Week 2

### Wave 2 (Sequential, P1)

Rebalancing Reactor consumes outputs from Wave 1:

- **M-PRD-127 (Rebalancing Reactor):** Event-driven reactor subscribing to 5 event types (regime change, drift, new leader, trade, wallet), enforcing cooldown, prioritizing triggers, persisting decisions, exposing status/history APIs. Outputs: 3 API endpoints, 2 new event types, Prometheus counters, audit trail.

**Start:** Week 3 (after Wave 1 complete)
**Completion:** Week 4

---

## Completed Features from Phase 14

Prerequisites now satisfied:

| Feature | PRD | Status |
|---------|-----|--------|
| Execution Quality Attribution | M-PRD-122 (Phase 14) | Complete |
| Leader Reputation & Decay Model | M-PRD-123 (Phase 14) | Complete |
| Additional Venue Adapters (Manifold, Metaculus) | M-PRD-124 (Phase 14) | Complete |

---

## Deferred Features (Future Phases)

All copy-trading features scoped in Phase 14's deferred list are now being implemented. **No features are deferred beyond Phase 15.**

After Phase 15 completes, copy-trading intelligence (portfolio construction, leader discovery, automated rebalancing) will be complete. Future phases will focus on:

- Backtesting multi-venue portfolios (Phase 16)
- Live execution and order routing (Phase 16+)
- Cross-repo coordination (crank integration)

---

## Integration Points

### With Phase 14

- M-PRD-125 uses `VenueRegistry` and venue adapters from M-PRD-124
- M-PRD-126 uses reputation engine from M-PRD-123
- M-PRD-127 uses attribution from M-PRD-122 for drift detection

### With Phase 12 (Event Bus)

- All 3 PRDs integrate with Dragonfly event bus (phase12 delivered)
- M-PRD-126 and M-PRD-127 publish new event types to bus

### With Phase 11 (Scheduler)

- M-PRD-126 uses Scheduler for automated job registration

---

## Success Metrics

Phase 15 will be considered complete when:

- **Portfolio coverage:** Can optimize portfolios across 4+ venues with no venue exceeding 40% allocation
- **Discovery velocity:** Discover 50+ new leaders per month across all venues
- **Rebalance responsiveness:** Portfolio rebalances within 5 minutes of regime change or drift alert
- **Audit trail:** 100% of rebalance decisions logged with trigger, outcome, weight deltas
- **Reliability:** Zero crashes in event-driven reactor; all triggers dequeued within 1 minute

---

## Timeline

| Milestone | Week | Owner | Status |
|-----------|------|-------|--------|
| Wave 1 PRD review & approval | Week 1 | Team | TBD |
| M-PRD-125 implementation | Weeks 1-2 | Team A | Pending |
| M-PRD-126 implementation | Weeks 1-2 | Team B | Pending |
| Wave 1 testing & integration | Week 2.5 | Team A+B | Pending |
| M-PRD-127 implementation | Weeks 3-4 | Team C | Pending |
| Wave 2 testing & documentation | Week 4.5 | Team C | Pending |
| Phase 15 sign-off | Week 5 | Team | Pending |

---

## Known Risks

| Risk | Probability | Severity | Mitigation |
|------|-------------|----------|-----------|
| Venue fee schedules unavailable for new venues | Medium | Low | Use sensible defaults; warn in logs |
| Correlation matrix heuristics inaccurate | Medium | Medium | Document heuristics; backtest in Phase 16; flag if correlation > 0.8 |
| Event bus flooding with discovery events | Low | Medium | Implement batch publishing; cooldown between events |
| Rebalance cooldown too conservative | Medium | Low | Make configurable; monitor `mentat_rebalance_total` metric |
| SLSQP slow with 100+ cross-venue leaders | Low | Medium | Cap leaders per venue to 20; implement early exit |

---

## Notes

- Phase 15 completes the copy-trading intelligence capability initiated in Phase 13.
- All features are now automatable; future phases focus on execution and backtesting.
- Cross-repo coordination (crank integration) deferred to Phase 16 or later.
