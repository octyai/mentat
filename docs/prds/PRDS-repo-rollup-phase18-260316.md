# PRDS -- Phase 18 Repo Rollup

**Phase:** 18 -- Research-to-Trading Integration
**Date:** 2026-03-16
**Status:** Complete (all phases implemented)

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
| Phase D: Venue Intelligence | M-PRD-132 | Research features wired into leader quality scoring | Complete |
| Phase C: Research Features in ONNX Vector | M-PRD-132 | Feature config + API + Crank ingestion for extended ONNX input | Complete |
| Bug Fix: OrdersHandler | M-PRD-132 | Settlement/reject event routing fix | Complete |

**Totals:** 1 PRD, 5 complete milestones, 51 new tests.

---

## Dependency Graph

```
Phase A: Calibration-Aware Fair Value → Complete
  ↓
Phase B: API Contract Documentation   → Complete (independent)
  ↓
Phase D: Venue Intelligence           → Complete (depends on A, feature store)
  ↓
Phase C: Research Features ONNX       → Complete (cross-repo: Mentat API + Crank ingestion)

Bug Fix: OrdersHandler                → Complete (independent)
```

### Dependency table

| Phase | Depends On | Reason |
|-------|-----------|--------|
| A: Calibration Fair Value | Phase 17 (calibration_bridge) | Uses CalibrationCurve from research module |
| B: API Contract Docs | Phase 17 (research endpoints) | Documents endpoints added in Phase 17 |
| D: Venue Intelligence | Phase A + feature_bridge | Queries feature store for published research features |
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

### Phase D: Venue Intelligence in Leader Quality
`polymarket/research_context.py`: `get_research_context(venue)` queries feature store for venue-level research features (Brier score, ECE, calibration bias, maker-taker dynamics, mispricing). `venue_intelligence_modifier()` computes ±5 pt additive modifier for the leader quality composite score.

`polymarket/leader_quality.py`: `compute_leader_quality()` accepts optional `research_context` parameter. When provided and non-empty, a `venue_intelligence` component is added to the score's components dict. Backward-compatible — None = zero change.

`polymarket/bundle.py`: Fetches research context with ImportError guard, passes to quality scorer.

### Phase C: Research Features in ONNX Feature Vector
`features/config.py`: `export_feature_config()` extended with `research_entity_id` and `research_feature_names` parameters. When set, writes `research_features` JSON section (`{entity_id, feature_names}`) into the feature config that Crank reads at startup.

`features/config.py`: `get_research_feature_names(entity_id)` returns fully qualified names (`research.{venue}.{key}`) from `VENUE_FEATURE_KEYS`.

`pipeline/run.py`: `PipelineConfig.research_features_entity_id` — when set, research feature names are included in the feature config export.

`api/app.py`: `/api/features/latest/{entity_id}` now merges research features from the feature store into the response alongside streaming engine features.

**Crank side** (separate repo commit): `research_features.rs` implements `ResearchFeaturesCache` with thread-safe `Arc<Mutex>` wrapper, background refresh via `spawn_refresh_task()`, and `append_research_features()` hot-path function. `MlConfig` extended with `research_features_{enabled,entity_id,refresh_s}`. `backtest_engine.rs` wires the extended vector into `strategy_signal()`. Full backward compatibility: when cache is absent or empty, inference proceeds with base 5 features only.

### Bug Fix: OrdersHandler Settlement/Reject
`CRANK_ORDER_SETTLEMENT` added to EventType enum. `_handle_settlement()` fixed to publish correct event type (was copy-paste publishing `CRANK_ORDER_FILL`). `_handle_reject()` added to route reject messages to `CRANK_ORDER_REJECT` (was silently dropped). Governance EVENT_AUDIT_MAP updated. Event count: 37 -> 38.

---

## Test Summary

| Test file | Count | Focus |
|-----------|-------|-------|
| test_fair_value_calibration.py | 18 | Polymarket/Kalshi calibration blending, cross-venue isolation |
| test_research_context.py | 24 | Venue intelligence modifier, quality integration, feature store retrieval |
| test_dragonfly_subscriber.py | +1 | OrdersHandler reject handler (new) |
| test_dragonfly_subscriber.py | ~1 | OrdersHandler settlement (strengthened assertions) |
| test_event_bus.py | ~1 | EventType count updated (37 -> 38) |
| test_sse.py | ~1 | SSE event types count updated (37 -> 38) |
| test_features.py | +6 | Research feature names, feature config with research section |
| test_api_integration_shapes.py | +2 | Features latest endpoint shape + unknown entity |
| **Total new** | **51** | 18 fair_value + 24 research context + 1 reject + 6 feature config + 2 API |
