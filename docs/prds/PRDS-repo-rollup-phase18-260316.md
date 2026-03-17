# PRDS -- Phase 18 Repo Rollup

**Phase:** 18 -- Research-to-Trading Integration
**Date:** 2026-03-16
**Status:** In Progress (Phase C planned)

---

## PRDs

| ID | Priority | Track | Description | Status |
|----|----------|-------|-------------|--------|
| M-PRD-132 | P0 | A | [Research-to-Trading Integration](PRD-P0-PHASE-18-research-trading-integration-260316.md) | In Progress |

## Milestones

| Milestone | Parent | Phases | Status |
|-----------|--------|--------|--------|
| Phase A: Calibration-Aware Fair Value | M-PRD-132 | Polymarket + Kalshi fair_value calibration blending | Complete |
| Phase B: API Contract Documentation | M-PRD-132 | 8 research endpoints documented in API_CONTRACT.md | Complete |
| Phase C: Research Features in Pipeline | M-PRD-132 | Research features in training pipeline (Crank contract change) | Planned |
| Bug Fix: OrdersHandler | M-PRD-132 | Settlement/reject event routing fix | Complete |

**Totals:** 1 PRD, 3 complete milestones + 1 planned, 19 new tests.

---

## Dependency Graph

```
Phase A: Calibration-Aware Fair Value → Complete
  ↓
Phase B: API Contract Documentation   → Complete (independent)
  ↓
Phase C: Research Features Pipeline   → Planned (requires Crank PRD)

Bug Fix: OrdersHandler                → Complete (independent)
```

### Dependency table

| Phase | Depends On | Reason |
|-------|-----------|--------|
| A: Calibration Fair Value | Phase 17 (calibration_bridge) | Uses CalibrationCurve from research module |
| B: API Contract Docs | Phase 17 (research endpoints) | Documents endpoints added in Phase 17 |
| C: Research Pipeline | Phase A | Builds on calibration infrastructure |
| Bug Fix: OrdersHandler | -- | Independent correctness fix |

---

## Features by Phase

### Phase A: Calibration-Aware Fair Value
`polymarket/fair_value.py`: `compute_fair_probabilities()` accepts `calibration_blend_weight` (0-1). When > 0 and a CalibrationCurve is cached for "polymarket", blends lognormal model output with empirical win-rate via IDW interpolation. Stores `fair_prob_model` alongside `fair_prob`.

`kalshi/fair_value.py`: `estimate_kalshi_fair_prob()` and `compute_kalshi_fair_probabilities()` accept same parameter. Blends heuristic model with empirical curve for "kalshi". Bounds preserved at [0.01, 0.99].

Both modules use lazy import of `mentat.research.calibration_bridge` with ImportError guard. Zero new deps for core.

### Phase B: API Contract Documentation
8 research endpoints added to `docs/API_CONTRACT.md`: analyses list/run, indexers list/run, calibration, features list/register, fee-accuracy. Full request/response documentation.

### Bug Fix: OrdersHandler Settlement/Reject
`CRANK_ORDER_SETTLEMENT` added to EventType enum. `_handle_settlement()` fixed to publish correct event type (was copy-paste publishing `CRANK_ORDER_FILL`). `_handle_reject()` added to route reject messages to `CRANK_ORDER_REJECT` (was silently dropped). Governance EVENT_AUDIT_MAP updated. Event count: 37 -> 38.

---

## Test Summary

| Test file | Count | Focus |
|-----------|-------|-------|
| test_fair_value_calibration.py | 18 | Polymarket/Kalshi calibration blending, cross-venue isolation |
| test_dragonfly_subscriber.py | +1 | OrdersHandler reject handler (new) |
| test_dragonfly_subscriber.py | ~1 | OrdersHandler settlement (strengthened assertions) |
| test_event_bus.py | ~1 | EventType count updated (37 -> 38) |
| test_sse.py | ~1 | SSE event types count updated (37 -> 38) |
| **Total new** | **19** | 18 fair_value calibration + 1 reject handler |
