# PRDM1 — Phase 18: Research-to-Trading Integration

**Parent PRD:** [PRD-P0-PHASE-18-research-trading-integration-260316.md](PRD-P0-PHASE-18-research-trading-integration-260316.md)

---

## Phase A: Calibration-Aware Fair Value

- [x] `polymarket/fair_value.py`: `calibration_blend_weight` parameter on `compute_fair_probabilities()`
- [x] `kalshi/fair_value.py`: `calibration_blend_weight` parameter on `estimate_kalshi_fair_prob()` and `compute_kalshi_fair_probabilities()`
- [x] Lazy import of `mentat.research.calibration_bridge` with ImportError guard
- [x] `fair_prob_model` column preserved when calibration active
- [x] 18 tests in `tests/test_fair_value_calibration.py`
- [x] 85 existing fair_value/calibration tests: zero regressions
- [ ] dataset contract changes: N/A (no Parquet schema changes)
- [ ] feature contract changes: N/A (fair_prob column semantics unchanged when blend_weight=0)
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: N/A

## Phase B: API Contract Documentation

- [x] 8 research endpoints added to API_CONTRACT.md quick reference table
- [x] Detailed request/response docs for all 8 endpoints
- [ ] dataset contract changes: N/A
- [ ] feature contract changes: N/A

## Phase D: Venue Intelligence in Leader Quality

- [x] `polymarket/research_context.py`: `get_research_context()` queries feature store
- [x] `polymarket/research_context.py`: `venue_intelligence_modifier()` computes ±5 pt modifier
- [x] `polymarket/leader_quality.py`: optional `research_context` parameter (backward-compatible)
- [x] `polymarket/bundle.py`: wired with ImportError guard
- [x] 24 tests in `tests/test_research_context.py`
- [x] 69 existing polymarket/bundle tests: zero regressions
- [ ] dataset contract changes: N/A
- [ ] feature contract changes: N/A (quality score semantics unchanged when no research data)
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: N/A

## Phase C: Research Features in ONNX Feature Vector

- [x] `PipelineConfig.research_features_entity_id` field added
- [x] `features/config.py`: `export_feature_config()` extended with `research_features` JSON section
- [x] `features/config.py`: `get_research_feature_names()` helper for fully qualified feature names
- [x] `pipeline/run.py`: wired research feature names into feature config export
- [x] `api/app.py`: `/api/features/latest/{entity_id}` merges research features from feature store
- [x] Crank PRD: `PRD-P0-PHASE-18C-research-features-ingestion-260316.md`
- [x] Crank: `research_features.rs` — cache, refresh, append, background task (10 tests)
- [x] Crank: `MlConfig` extended with `research_features_{enabled,entity_id,refresh_s}`
- [x] Crank: `mentat_client.rs` — `get_latest_features()` + `LatestFeaturesResponse`
- [x] Crank: `backtest_engine.rs` — feature vector extension in `strategy_signal()`
- [x] 6 feature config tests in `tests/test_features.py`
- [x] 2 API endpoint tests in `tests/test_api_integration_shapes.py`
- [ ] dataset contract changes: N/A
- [x] feature contract changes: feature config JSON extended with `research_features` section
- [ ] training + evaluation outputs: N/A (constant features don't change model selection)
- [x] export + ingestion validation: Crank reads `research_features.feature_names` from config JSON
- [ ] parity test pass/fail: pending (requires trained model with extended vector)

## Bug Fix: OrdersHandler Settlement/Reject

- [x] Add `CRANK_ORDER_SETTLEMENT` to EventType enum
- [x] Fix `_handle_settlement()` to publish `CRANK_ORDER_SETTLEMENT` (was `CRANK_ORDER_FILL`)
- [x] Add `_handle_reject()` to publish `CRANK_ORDER_REJECT`
- [x] Add `CRANK_ORDER_SETTLEMENT` to governance EVENT_AUDIT_MAP
- [x] Update event count tests (37 -> 38)
- [x] Add `test_orders_handler_reject` test
- [x] Fix `test_orders_handler_settlement` to verify correct event type
