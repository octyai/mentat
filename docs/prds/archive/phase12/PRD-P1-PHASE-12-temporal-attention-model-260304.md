# PRD — Temporal Attention Model

**Doc ID:** M-PRD-113
**Priority:** P1
**Phase scope:** Phase 12 — Track C (ML Research)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement a numpy-based temporal attention estimator with temporal feature preparation (sliding window, positional encoding), ONNX export of the attention mechanism, and performance benchmarks against baseline models.

---

## Context

Traditional feature engineering uses fixed lookback windows that weight all timesteps equally. Temporal attention allows the model to learn which historical timesteps are most relevant for current predictions. The `src/mentat/training/attention.py` module implements the numpy-based attention estimator, and `src/mentat/features/temporal.py` provides temporal feature preparation.

A numpy-based implementation avoids PyTorch/TensorFlow dependencies while providing the core attention mechanism for trading signal generation.

---

## Phase Scope

1. **Temporal feature preparation:** Sliding window extraction from time series; positional encoding (sinusoidal) appended to feature vectors; configurable window size and stride
2. **Attention estimator:** Scaled dot-product attention with Q/K/V projection matrices; softmax normalization; multi-head support (1-4 heads); numpy-only implementation
3. **Training loop:** Gradient descent on attention weights using finite differences; L2 regularization; early stopping on validation loss
4. **ONNX export:** Export attention mechanism as ONNX graph; input = windowed features; output = attention-weighted representation
5. **Benchmark:** Compare attention model vs. fixed-window baseline on PnL, Sharpe ratio, and prediction accuracy across 3 market regimes

---

## Non-goals

- No GPU acceleration (CPU numpy only)
- No transformer architecture (single attention layer, not full transformer)
- No online updating of attention weights (batch training only)

---

## Interfaces / Contracts

**TemporalAttention API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| prepare_features | `prepare_features(series, window_size, stride) -> ndarray` | Extract windowed features with positional encoding |
| fit | `fit(X_windows, y, n_heads, lr, epochs) -> AttentionWeights` | Train attention weights |
| predict | `predict(X_windows, weights) -> ndarray` | Attention-weighted predictions |
| export_onnx | `export_onnx(weights, path) -> str` | Export to ONNX format |

---

## Acceptance Criteria

- Temporal feature preparation produces correct windowed arrays with positional encoding
- Attention estimator converges on synthetic attention-friendly data (loss decreases monotonically)
- Multi-head attention produces different attention patterns per head
- ONNX export valid; inference matches numpy predictions within 1e-5
- Benchmark shows attention model outperforms fixed-window baseline by >5% Sharpe on trending regime
- Unit tests for feature preparation, attention computation, ONNX parity
- Integration test: end-to-end train, export, infer on historical data

---

## Risks

| Risk | Mitigation |
|------|------------|
| Numpy attention too slow for large window sizes | Cap window size at 100; profile and optimize inner loops |
| Finite-difference gradients are noisy and slow | Use central differences; batch gradients; consider autograd later |
| Attention patterns not interpretable | Log attention heatmaps; validate against known market events |

---

## Cross-Repo Work Items

- `[repo: mentat]` Attention estimator in src/mentat/training/attention.py
- `[repo: mentat]` Temporal features in src/mentat/features/temporal.py
- `[repo: mentat]` ONNX export in src/mentat/export/
