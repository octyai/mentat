# PRDS — Phase 14 Repo Rollup

**Phase:** 14 — Copy Trading Intelligence: Attribution, Reputation, Multi-Venue
**Date:** 2026-03-15
**Status:** Complete

---

## PRDs

| ID | Priority | Track | Description | Status |
|----|----------|-------|-------------|--------|
| M-PRD-122 | P0 | A | [Execution Quality Attribution](PRD-P0-PHASE-14-execution-quality-attribution-260315.md) | Complete |
| M-PRD-123 | P0 | B | [Leader Reputation & Decay Model](PRD-P0-PHASE-14-leader-reputation-decay-model-260315.md) | Complete |
| M-PRD-124 | P1 | C | [Additional Venue Adapters](PRD-P1-PHASE-14-additional-venue-adapters-260315.md) | Complete |

## Milestones

| Milestone | Parent | Tasks | Tests | Status |
|-----------|--------|-------|-------|--------|
| [PRDM1 Attribution](PRDM1-P0-PHASE-14-execution-quality-attribution-260315.md) | M-PRD-122 | 12 | 29 pass | Complete |
| [PRDM1 Reputation](PRDM1-P0-PHASE-14-leader-reputation-decay-model-260315.md) | M-PRD-123 | 14 | 65 pass | Complete |
| [PRDM1 Venue Adapters](PRDM1-P1-PHASE-14-additional-venue-adapters-260315.md) | M-PRD-124 | 16 | 84 pass | Complete |

**Totals:** 3 PRDs, 3 milestones, 42 tasks, 178 tests passing. 2 documentation tasks remaining.

---

## Dependency Graph

```
Wave 1 (P0 — parallel):
  M-PRD-122 Execution Quality Attribution       ✓ COMPLETE
  M-PRD-124 Additional Venue Adapters (P1)       ✓ COMPLETE

Wave 2 (P0 — after Wave 1):
  M-PRD-123 Leader Reputation & Decay            ✓ COMPLETE
```

---

## Completed Tasks

- Track B (Reputation): 14/14 tasks — EWMA engine, regime-conditional decay, SQLite persistence, 3 API endpoints, portfolio integration, Prometheus gauge
- Track A (Attribution): 12/12 implementation tasks — 5-factor PnL decomposition, leader/portfolio aggregation, SQLite persistence, 3 API endpoints, Prometheus counter
- Track C (Venue Adapters): 15/16 implementation tasks — Manifold Markets adapter + client, Metaculus adapter + client, capabilities property on ABC, 4-venue registry, list_venues with capabilities

---

## Remaining

- Track A: 1 documentation task (API_CONTRACT.md)
- Track C: 1 documentation task (venues README.md)

---

## Deferred Features (Future Phases)

The following copy-trading features are scoped but deferred to post-Phase 14:

| Feature | Description | Depends on |
|---------|-------------|------------|
| Cross-venue portfolio construction | Extend `portfolio.py` SLSQP optimization across Polymarket + Kalshi + Manifold | M-PRD-124 (venue adapters) ✓ |
| Live leader discovery / wallet monitoring | Automated on-chain scanning to surface new high-quality leaders | M-PRD-123 (reputation model for scoring) ✓ |
| Real-time rebalancing loop | Streaming engine reacting to Dragonfly events (quality drops, regime changes, new leaders) | M-PRD-122 (attribution) ✓, M-PRD-123 (reputation) ✓ |

These will be scoped as Phase 15 PRDs. All prerequisites are now satisfied.
