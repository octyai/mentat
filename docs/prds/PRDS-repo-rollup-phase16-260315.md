# PRDS — Phase 16 Repo Rollup

**Phase:** 16 — Copy-Trading Backtesting & Lifecycle Automation
**Date:** 2026-03-15
**Status:** Complete

---

## PRDs

| ID | Priority | Track | Description | Status |
|----|----------|-------|-------------|--------|
| M-PRD-128 | P0 | A | [Lifecycle Wiring](PRD-P0-PHASE-16-lifecycle-wiring-260315.md) | Complete |
| M-PRD-129 | P0 | B | [Copy-Trading Portfolio Backtester](PRD-P0-PHASE-16-copy-trading-backtester-260315.md) | Complete |
| M-PRD-130 | P1 | C | [Portfolio Performance Tracker](PRD-P1-PHASE-16-portfolio-performance-tracker-260315.md) | Complete |

## Milestones

| Milestone | Parent | Tasks | Status |
|-----------|--------|-------|--------|
| [PRDM1 Lifecycle Wiring](PRDM1-P0-PHASE-16-lifecycle-wiring-260315.md) | M-PRD-128 | 8 | Complete |
| [PRDM1 Copy-Trading Backtester](PRDM1-P0-PHASE-16-copy-trading-backtester-260315.md) | M-PRD-129 | 19 | Complete |
| [PRDM1 Portfolio Performance Tracker](PRDM1-P1-PHASE-16-portfolio-performance-tracker-260315.md) | M-PRD-130 | 12 | Complete |

**Totals:** 3 PRDs, 3 milestones, 39 tasks, 35 tests passing.

---

## Dependency Graph

```
Wave 1 (P0 — parallel, no dependencies):
  M-PRD-128 Lifecycle Wiring                       → Complete ✓
  M-PRD-129 Copy-Trading Portfolio Backtester     → Complete ✓

Wave 2 (P1 — after Wave 1):
  M-PRD-130 Portfolio Performance Tracker          → Complete ✓
```

### Dependency table

| PRD | Depends On | Reason |
|-----|-----------|--------|
| M-PRD-128 | Phase 12 (Scheduler), Phase 15 (Reactor) | Auto-start scheduler and reactor during app lifespan |
| M-PRD-129 | Phase 15 (Portfolio Optimizer), Phase 14 (Venues) | Use CrossVenuePortfolioBuilder for allocations; VenueRegistry for fees |
| M-PRD-130 | Phase 15 (Rebalancing Reactor), Phase 15 (Portfolio Optimizer) | Subscribe to REBALANCE_EXECUTED and OPTIMIZE_COMPLETED events |

---

## Features by Wave

### Wave 1 (Parallel, P0)

Both Wave 1 features are independent and can be implemented in parallel:

- **M-PRD-128 (Lifecycle Wiring):** Auto-start scheduler and reactor during FastAPI lifespan; configurable via env vars (MENTAT_AUTO_SCHEDULER, MENTAT_AUTO_REACTOR); discovery scan interval configurable via MENTAT_SCHED_DISCOVERY_SCAN_SECONDS. Outputs: 4 API endpoints (reactor start/stop/status, scheduler status), env var integration, graceful shutdown.

- **M-PRD-129 (Copy-Trading Backtester):** Offline backtest engine for copy-trading strategies; replays historical leader trades, applies allocation methods (equal_weight, edge_weighted, quality_weighted), quality filters, venue/leader caps, periodic rebalancing. Computes performance metrics (Sharpe, Sortino, Calmar, drawdown, win rate) and 5-factor attribution per leader. Outputs: 1 API endpoint, backtester module with orchestration function.

**Start:** Week 1
**Completion:** Week 2

### Wave 2 (Sequential, P1)

Portfolio tracker consumes outputs from Wave 1 (optional; completes Phase 16 feature coverage):

- **M-PRD-130 (Portfolio Performance Tracker):** Tracks portfolio state snapshots on optimize/rebalance events; persists to SQLite; computes weight stability metrics (turnover, leader adds/removes). Outputs: 2 API endpoints (history, performance), Prometheus metrics for stability and turnover.

**Start:** Week 3 (after Wave 1 complete)
**Completion:** Week 4

---

## Completed Features from Phase 15

Prerequisites now satisfied:

| Feature | PRD | Status |
|---------|-----|--------|
| Cross-Venue Portfolio Construction | M-PRD-125 (Phase 15) | Complete |
| Leader Discovery Pipeline | M-PRD-126 (Phase 15) | Complete |
| Rebalancing Reactor | M-PRD-127 (Phase 15) | Complete |

---

## Deferred Features (Future Phases)

No features deferred from Phase 16. All tracks (A, B, C) complete.

Future phases will focus on:

- Live execution order routing and fill handling (Phase 17)
- Cross-venue arbitrage detection and execution (Phase 17+)
- Advanced backtesting: leverage, short positions, multi-asset (Phase 17+)
- Cross-repo coordination (crank integration, model pipeline) (Phase 17+)

---

## Integration Points

### With Phase 15

- M-PRD-128 uses Scheduler from Phase 12 (delivered) and RebalancingReactor from Phase 15
- M-PRD-129 uses CrossVenuePortfolioBuilder from Phase 15 for allocation methods
- M-PRD-130 listens to REBALANCE_EXECUTED and OPTIMIZE_COMPLETED events from Phase 15

### With Phase 14

- M-PRD-129 uses VenueRegistry and fee schedules from Phase 14
- M-PRD-129 uses LeaderQualityScore from Phase 14

### With Phase 12 (Event Bus)

- M-PRD-128 integrates scheduler with lifespan
- M-PRD-130 subscribes to events via DragonflyMessageBus

---

## Success Metrics

Phase 16 will be considered complete when:

- **Lifecycle automation:** Scheduler and reactor auto-start on app startup; configurable via env vars; survive shutdown and restart
- **Backtest coverage:** Can backtest 1-year history with 50+ leaders across 4 venues in <5 seconds; allocation methods functional
- **Performance metrics:** Sharpe, Sortino, Calmar, max drawdown computed correctly; match reference calculations
- **Attribution:** 5-factor attribution per leader decomposes total PnL; error margin < 0.1 bps
- **Portfolio tracking:** Snapshots persist; weight stability computed correctly; APIs return paginated results
- **Reliability:** Zero crashes in lifecycle startup/shutdown; all backtest edge cases handled gracefully
- **Test coverage:** 35 new tests passing; all acceptance criteria met

---

## Timeline

| Milestone | Week | Owner | Status |
|-----------|------|-------|--------|
| Phase 16 PRD review & approval | Week 1 | Team | Complete |
| M-PRD-128 implementation | Weeks 1-2 | Team A | Complete |
| M-PRD-129 implementation | Weeks 1-2 | Team B | Complete |
| Wave 1 testing & integration | Week 2.5 | Team A+B | Complete |
| M-PRD-130 implementation | Weeks 3-4 | Team C | Complete |
| Wave 2 testing & documentation | Week 4.5 | Team C | Complete |
| Phase 16 sign-off | Week 5 | Team | Complete |

---

## Known Risks

| Risk | Probability | Severity | Mitigation |
|------|-------------|----------|-----------|
| Scheduler discovery scan blocks reactor startup | Low | Medium | Run both in parallel using asyncio.gather(); monitor startup logs |
| Historical leader trade data incomplete | Medium | Medium | Document data source; flag gaps with warnings; document survivorship bias |
| Backtest slippage assumptions unrealistic | Medium | Medium | Use venue-specific historical estimates; document assumptions; compare against live results |
| Portfolio snapshot query slow with millions of records | Low | Medium | Implement aggregation tables for daily/weekly summaries; index by timestamp |
| Correlation matrix heuristics drift over time | Medium | Low | Backtest in Phase 16; update heuristics in Phase 17 based on live results |

---

## Notes

- Phase 16 completes the copy-trading automation capability initiated in Phase 13.
- Lifecycle wiring enables production-ready auto-startup of all background services.
- Copy-trading backtester enables offline validation before live deployment; reduces operational risk.
- Portfolio tracker provides complete audit trail of portfolio evolution over time.
- All 35 tests passing; ready for production deployment.
- Future phases focus on live execution, order routing, and cross-repo coordination.
