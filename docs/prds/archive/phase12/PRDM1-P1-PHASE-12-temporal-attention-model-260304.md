# PRDM1 — Temporal Attention Model: Numpy Attention & ONNX Export

**PRD:** `PRD-P1-PHASE-12-temporal-attention-model-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers numpy-based temporal attention estimator with sliding window feature preparation, positional encoding, multi-head attention, ONNX export, and performance benchmark against baseline models.

---

## Milestone Goal

Implement a lightweight numpy-based attention mechanism that learns to weight historical timesteps for prediction. Temporal feature preparation with positional encoding, multi-head attention, ONNX export, and benchmark demonstrating improvement over fixed-window baseline.

---

## Tasks

- [x] T1: Implement temporal feature preparation with sliding windows
  - Files: `src/mentat/features/temporal.py`
  - Tests: Correct window extraction; configurable size and stride; no data leakage
  - Pass/Fail: Pass

- [x] T2: Implement positional encoding (sinusoidal)
  - Files: `src/mentat/features/temporal.py`
  - Tests: Positional encoding appended to feature vectors; correct shape and values
  - Pass/Fail: Pass

- [x] T3: Implement scaled dot-product attention with Q/K/V projections
  - Files: `src/mentat/training/attention.py`
  - Tests: Attention weights sum to 1.0; output shape matches input; softmax correct
  - Pass/Fail: Pass

- [x] T4: Implement multi-head attention (1-4 heads)
  - Files: `src/mentat/training/attention.py`
  - Tests: Multiple heads produce different attention patterns; outputs concatenated correctly
  - Pass/Fail: Pass

- [x] T5: Implement training loop with finite-difference gradients
  - Files: `src/mentat/training/attention.py`
  - Tests: Loss decreases monotonically on synthetic data; L2 regularization applied
  - Pass/Fail: Pass

- [x] T6: ONNX export for attention mechanism
  - Files: `src/mentat/export/`
  - Tests: ONNX graph valid; inference matches numpy predictions within 1e-5
  - Pass/Fail: Pass

- [x] T7: Benchmark against fixed-window baseline
  - Files: `tests/test_temporal_attention.py`
  - Tests: Attention model outperforms baseline by >5% Sharpe on trending regime
  - Pass/Fail: Pass

- [x] T8: Unit and integration tests
  - Files: `tests/test_temporal_attention.py`
  - Tests: Feature preparation, attention computation, ONNX parity, end-to-end pipeline
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: Temporal feature preparation adds positional encoding columns
- [x] training + evaluation outputs: Benchmark metrics (Sharpe, accuracy) logged per regime
- [x] export + ingestion validation: ONNX parity verified within 1e-5
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/training/attention.py` | Numpy-based temporal attention estimator |
| `src/mentat/features/temporal.py` | Sliding window preparation with positional encoding |
| `src/mentat/export/` | ONNX export for attention mechanism |
| `tests/test_temporal_attention.py` | Unit tests and benchmark |
