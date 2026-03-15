# PRD — Crank Ensemble ONNX Bundle Loading

**Doc ID:** M-PRD-130
**Priority:** P1
**Phase scope:** Phase 12 — Track A
**Status:** Stub (pending Crank implementation)
**Owner:** Crank (spec authored by Mentat)
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Update Crank's `ModelManager` to detect `BundleType::ENSEMBLE`, load N base model `.onnx` files plus a `meta_learner.onnx`, read `ensemble_config.json`, and apply the configured combine strategy (stacking, weighted average, or majority voting) at inference time.

---

## Context

Phase 12 in Mentat introduces ensemble methods (M-PRD-112) that export model bundles containing multiple ONNX artifacts instead of a single `.onnx` file. An ensemble bundle ships:

- **N base model files:** `base_model_0.onnx`, `base_model_1.onnx`, ..., `base_model_{N-1}.onnx`
- **Meta-learner:** `meta_learner.onnx` (used in stacking mode; absent for weighted/voting)
- **Configuration:** `ensemble_config.json` describing the combine strategy, base model weights, input/output tensor names, and feature routing

Crank currently assumes a single `.onnx` file per model artifact. This PRD specifies the changes needed to support ensemble bundles.

---

## Dependencies

- **M-PRD-112** (Ensemble Methods) in Mentat — defines bundle format, export pipeline, and ensemble_config.json schema
- Crank's existing `ModelManager` and ONNX session infrastructure

---

## Requirements

### Bundle Detection

1. **BundleType enum:** Extend Crank's model loading to recognize `BundleType::SINGLE` (current behavior) and `BundleType::ENSEMBLE`.
2. **Detection logic:** If the model artifact directory contains `ensemble_config.json`, treat it as `BundleType::ENSEMBLE`. Otherwise, fall back to `BundleType::SINGLE`.

### Ensemble Loading

1. **Parse `ensemble_config.json`:** Read combine strategy, base model list, weights (if weighted), and meta-learner path (if stacking).
2. **Load base models:** Create one ONNX `InferenceSession` per base model file. Validate that each model's input/output tensor names match the config.
3. **Load meta-learner (stacking only):** If `combine_strategy == "stacking"`, load `meta_learner.onnx` as an additional session. Its input tensor dimensions must equal the number of base model outputs.
4. **Session caching:** Reuse existing ONNX session caching (M-PRD-063) for each sub-model session.

### Inference Combine Strategies

1. **Stacking:** Run all base models, concatenate their outputs into a feature vector, feed into the meta-learner, return the meta-learner's output.
2. **Weighted average:** Run all base models, compute a weighted average of their prediction scores using weights from `ensemble_config.json`.
3. **Majority voting:** Run all base models, return the class with the most votes (for classification tasks) or the median prediction (for regression tasks).

### Configuration

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `ensemble_max_base_models` | `u32` | `10` | Maximum number of base models in an ensemble |
| `ensemble_inference_timeout_ms` | `u64` | `5000` | Timeout for full ensemble inference |
| `ensemble_parallel_inference` | `bool` | `true` | Run base models in parallel (vs sequential) |

### Error Handling

- If any base model fails to load: log error, reject the entire ensemble, fall back to the previous active model.
- If a base model times out during inference: log warning, exclude its output, continue with remaining models (if >= 50% succeed). If < 50% succeed, return error.
- If `ensemble_config.json` is malformed: log error, reject the bundle.

---

## Non-goals

- No training or retraining of ensemble models in Crank (Mentat-only responsibility).
- No dynamic ensemble composition at runtime (config is static per bundle).
- No support for heterogeneous input schemas across base models (all base models share the same feature vector).

---

## Interfaces / Contracts

### ensemble_config.json Schema (from Mentat)

```json
{
  "bundle_type": "ensemble",
  "combine_strategy": "stacking",
  "base_models": [
    {
      "name": "xgboost_regime",
      "file": "base_model_0.onnx",
      "weight": 0.4,
      "input_name": "features",
      "output_name": "prediction"
    },
    {
      "name": "lstm_momentum",
      "file": "base_model_1.onnx",
      "weight": 0.35,
      "input_name": "features",
      "output_name": "prediction"
    },
    {
      "name": "transformer_micro",
      "file": "base_model_2.onnx",
      "weight": 0.25,
      "input_name": "features",
      "output_name": "prediction"
    }
  ],
  "meta_learner": {
    "file": "meta_learner.onnx",
    "input_name": "base_predictions",
    "output_name": "final_prediction"
  },
  "feature_contract_version": "2.1.0"
}
```

### Hot-Swap Integration

Ensemble bundles integrate with the existing promotion hot-swap flow (M-PRD-068):
- `promotion.decided` SSE event includes `bundle_type: "ensemble"` in its payload
- `ModelManager::swap_model()` branches on `BundleType` to load single vs ensemble

---

## Acceptance Criteria

- Crank detects ensemble bundles via `ensemble_config.json` presence
- All three combine strategies (stacking, weighted, voting) produce correct outputs
- Base model sessions are cached and reused across inference calls
- Parallel inference executes base models concurrently when enabled
- Graceful degradation when individual base models fail (>= 50% threshold)
- Malformed config or missing ONNX files rejected with clear error logs
- Hot-swap works for ensemble bundles via existing promotion flow

---

## Risks

| Risk | Mitigation |
|------|------------|
| Ensemble inference latency exceeds single-model latency | Parallel inference + configurable timeout |
| Memory pressure from N concurrent ONNX sessions | Configurable `ensemble_max_base_models` cap |
| Bundle format drift between Mentat export and Crank loader | `feature_contract_version` field in config; parity tests |

---

## Cross-Repo Work Items

- `[repo: crank]` Extend `ModelManager` with `BundleType::ENSEMBLE` detection and loading
- `[repo: crank]` Implement stacking/weighted/voting combine strategies
- `[repo: crank]` Update hot-swap flow to handle ensemble bundles
- `[repo: mentat]` M-PRD-112 defines ensemble export format and `ensemble_config.json` schema
- Depends on: M-PRD-112 (Ensemble Methods), M-PRD-063 (ONNX session caching), M-PRD-068 (hot-swap)
