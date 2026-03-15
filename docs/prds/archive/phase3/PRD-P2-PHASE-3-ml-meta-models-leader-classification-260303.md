# PRD: ML Meta-Models for Leader Classification (M-PRD-034)

**Priority:** P2-1 | **Phase:** 3c | **Last updated:** 2026-03-03

---

## Context / Problem

Leader classification uses heuristic rules (4 families: directional, breakout, mean_reversion, barrier_range). With sufficient labeled data from Phases 2–3a, a LightGBM multiclass model can improve accuracy and confidence calibration.

## Phase scope

Phase 3c only. Builds on existing classification infrastructure and POLYMARKET_EDGE bundles.

## Non-goals

- Replacing heuristics entirely (ML path has heuristic fallback)
- Online/incremental learning
- Deep learning architectures

## Requirements

### P0

1. Training data collection from POLYMARKET_EDGE bundles (weak labels)
2. Extended leader features (trade buckets, PnL quantiles, session entropy)
3. LightGBM multiclass training with stratified k-fold CV
4. Platt scaling calibration per class
5. Evaluation metrics: precision/recall/F1, confusion matrix
6. Heuristic comparison (accuracy delta)

### P1

7. ONNX export for LightGBM model
8. ML inference path in `classify_leader()` with heuristic fallback
9. `ClassificationResult.method` field ("heuristic" or "ml_model")
10. Include ONNX in polymarket bundles when available

## Interfaces / Contracts

- `lightgbm>=4.0` dependency added
- `onnxmltools>=1.12` dependency added (PRDM2)
- `ClassificationResult` gains `method` field
- Optional `leader_model.onnx` in POLYMARKET_EDGE bundles

## Acceptance criteria

- [ ] collect_weak_labels() extracts labels from bundles
- [ ] Extended features compute trade size, PnL quantiles, session entropy
- [ ] LightGBM trains with stratified k-fold, reports CV accuracy
- [ ] Calibration produces probability outputs summing to 1
- [ ] Evaluation returns precision/recall/F1 per class
- [ ] compare_to_heuristic() reports accuracy delta
- [ ] ONNX export produces valid model file
- [ ] classify_leader() uses ML when model available, heuristic fallback
- [ ] ClassificationResult.method distinguishes source
- [ ] 24 tests pass

## Risks

- Insufficient labeled data for 4-class classification (mitigated: fallback to heuristic)
- LightGBM optional dependency may not be installed (mitigated: sklearn fallback)

## Milestones

| PRDM# | Description | Tasks | Tests |
|--------|-------------|-------|-------|
| PRDM1 | Training pipeline + evaluation | 7 | 14 |
| PRDM2 | ONNX export + inference integration | 6 | 10 |
