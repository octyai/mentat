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

### Phase D: Venue Intelligence in Leader Quality (DONE)

- [x] `polymarket/research_context.py`: `get_research_context(venue)` queries the
      feature store for venue-level research features (Brier score, ECE, calibration
      bias, maker-taker dynamics, mispricing).
- [x] `polymarket/research_context.py`: `venue_intelligence_modifier()` computes a
      ±5 point modifier from venue calibration quality and microstructure signals.
- [x] `polymarket/leader_quality.py`: `compute_leader_quality()` accepts optional
      `research_context` parameter. When provided, applies venue intelligence modifier
      to the composite score. Backward-compatible (default None = no change).
- [x] `polymarket/bundle.py`: Wired — fetches research context for "polymarket"
      and passes it to the quality scorer. ImportError guard for optional deps.
- [x] 24 tests in `tests/test_research_context.py`:
      12 modifier unit tests, 7 quality integration tests, 5 retrieval/config tests.
- [x] Zero regressions: 69 existing polymarket/bundle tests pass unchanged.

### Phase C: Research Features in ONNX Feature Vector (COMPLETE)

**Status: Complete (cross-repo implementation).**

Extends the ONNX feature vector from `[1,5]` (order-book only) to `[1,5+N]`
(order-book + research features). Research features are venue-level signals
(Brier score, ECE, calibration bias, maker-taker dynamics, mispricing) fetched
from Mentat's feature store and cached by Crank.

**Mentat side:**
- `features/config.py`: `export_feature_config()` extended with `research_features`
  section in feature config JSON. `get_research_feature_names()` helper.
- `pipeline/run.py`: `PipelineConfig.research_features_entity_id` includes research
  feature names in feature config export.
- `api/app.py`: `/api/features/latest/{entity_id}` merges research features from
  the feature store into the streaming engine response.
- 6 feature config tests, 2 API endpoint tests.

**Crank side** (separate commit: `PRD-P0-PHASE-18C-research-features-ingestion-260316.md`):
- `research_features.rs`: `ResearchFeaturesCache` with `Arc<Mutex>` wrapper,
  `refresh_cache()` async fetch, `append_research_features()` hot-path append,
  `spawn_refresh_task()` background periodic refresh. 10 unit tests.
- `config.rs`: `MlConfig.research_features_{enabled,entity_id,refresh_s}`.
- `mentat_client.rs`: `get_latest_features()` + `LatestFeaturesResponse`.
- `backtest_engine.rs`: `strategy_signal()` extends feature vector before inference.
- Full backward compatibility: inference proceeds with base features when cache unavailable.

## Contracts

- `fair_prob` column semantics: Unchanged when `calibration_blend_weight=0`
  (default). When > 0, `fair_prob` is a blend; `fair_prob_model` preserves
  the raw model output.
- `compute_fair_probabilities()` signature: Backwards-compatible (new parameter
  has default value 0.0).
- `estimate_kalshi_fair_prob()` signature: Backwards-compatible.
- `compute_kalshi_fair_probabilities()` signature: Backwards-compatible.
- No Crank contract changes in Phase A/B.
- **Phase C Crank contract change**: Feature config JSON extended with
  `research_features: { entity_id, feature_names }` section. Crank reads
  this at startup to know which features to cache from Mentat API.
  Crank PRD: `PRD-P0-PHASE-18C-research-features-ingestion-260316.md`.

## Verification

- 18 new tests (all passing): `tests/test_fair_value_calibration.py`
- 85 existing tests: zero regressions
- API_CONTRACT.md: 8 endpoints documented
