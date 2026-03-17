# PRD-P0-PHASE-18: Research-to-Trading Integration

**Date**: 2026-03-16
**Priority**: P0
**Phase**: 18
**Status**: In Progress

## Summary

Wire the research module's empirical calibration data into the live trading
pipeline so that fair value estimation, edge computation, and position sizing
benefit from historical market microstructure analysis.

## Motivation

Phase 17 integrated the PMA research module (221 tests, 22 analyses, on-chain
indexers). However, the data it produces was not consumed by any trading
component:

- `calibration_bridge.py` cached per-venue CalibrationCurves but
  `polymarket/fair_value.py` and `kalshi/fair_value.py` ignored them.
- 20+ research features were published to the feature store but the ML
  training pipeline only uses 4 hardcoded order-book features.
- 8 research API endpoints were undocumented in API_CONTRACT.md.

## Scope

### Phase A: Calibration-Aware Fair Value (DONE)

- [x] `polymarket/fair_value.py`: Add `calibration_blend_weight` parameter to
      `compute_fair_probabilities()`. When > 0 and a polymarket CalibrationCurve
      is cached, blend the lognormal model output with the empirical win-rate
      probability using IDW interpolation.
- [x] `kalshi/fair_value.py`: Add `calibration_blend_weight` parameter to
      both `estimate_kalshi_fair_prob()` and `compute_kalshi_fair_probabilities()`.
      When > 0 and a kalshi CalibrationCurve is cached, blend the heuristic
      model output with the empirical value.
- [x] Both modules: Store `fair_prob_model` (raw model output) alongside
      `fair_prob` (final blended) when calibration is active.
- [x] Lazy import: `mentat.research.calibration_bridge` is imported inside the
      blending block with `ImportError` handling. Zero new deps for core.
- [x] 18 tests: 7 Polymarket, 8 Kalshi, 3 cross-venue isolation.
- [x] Zero regressions across 85 existing fair_value/calibration tests.

### Phase B: API Contract Documentation (DONE)

- [x] Add 8 research endpoints to API_CONTRACT.md quick reference table.
- [x] Add detailed endpoint documentation for all 8 endpoints:
      GET/POST analyses, GET/POST indexers, GET calibration, GET/POST features,
      GET fee-accuracy.

### Phase C: Research Features in Training Pipeline (PLANNED)

**Status: Requires Crank contract PRD.**

Adding research-derived features (calibration bias, maker-taker gap, etc.)
to the ML training pipeline changes the ONNX feature vector contract with Crank.
Per CLAUDE.md rules, this requires:

1. A PRD in Crank documenting required ingestion changes.
2. Parity tests for the new feature vector.
3. Crank's `FeaturePipe` to supply research features at inference time.

**Design sketch:**
- `PipelineConfig.research_features: list[str]` — optional list of feature store
  feature names to include as constant columns (venue-level aggregates).
- `run_pipeline()` queries feature store for latest values, appends to X matrix.
- Feature config and ONNX model include the extended feature vector.
- Crank queries `/api/features/latest/{entity_id}` at startup and caches.

This phase will be implemented when the Crank-side PRD is complete.

## Contracts

- `fair_prob` column semantics: Unchanged when `calibration_blend_weight=0`
  (default). When > 0, `fair_prob` is a blend; `fair_prob_model` preserves
  the raw model output.
- `compute_fair_probabilities()` signature: Backwards-compatible (new parameter
  has default value 0.0).
- `estimate_kalshi_fair_prob()` signature: Backwards-compatible.
- `compute_kalshi_fair_probabilities()` signature: Backwards-compatible.
- No Crank contract changes in Phase A/B.

## Verification

- 18 new tests (all passing): `tests/test_fair_value_calibration.py`
- 85 existing tests: zero regressions
- API_CONTRACT.md: 8 endpoints documented
