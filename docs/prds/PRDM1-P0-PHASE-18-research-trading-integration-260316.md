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

## Phase C: Research Features in Training Pipeline (PLANNED)

- [ ] `PipelineConfig.research_features` field
- [ ] Feature store query and constant-column augmentation in `run_pipeline()`
- [ ] Feature config export with extended feature vector
- [ ] Crank contract PRD for extended feature vector ingestion
- [ ] Parity tests for new feature vector

## Bug Fix: OrdersHandler Settlement/Reject

- [x] Add `CRANK_ORDER_SETTLEMENT` to EventType enum
- [x] Fix `_handle_settlement()` to publish `CRANK_ORDER_SETTLEMENT` (was `CRANK_ORDER_FILL`)
- [x] Add `_handle_reject()` to publish `CRANK_ORDER_REJECT`
- [x] Add `CRANK_ORDER_SETTLEMENT` to governance EVENT_AUDIT_MAP
- [x] Update event count tests (37 -> 38)
- [x] Add `test_orders_handler_reject` test
- [x] Fix `test_orders_handler_settlement` to verify correct event type
