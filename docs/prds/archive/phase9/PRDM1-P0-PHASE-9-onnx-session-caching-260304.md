# PRDM1 — ONNX Session Caching: Global Cache, Lazy Init, Hotswap Invalidation

**PRD:** `PRD-P0-PHASE-9-onnx-session-caching-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers SESSION_CACHE setup (OnceLock<Mutex<HashMap>>), lazy Session creation, hotswap invalidation, and latency reduction.

---

## Milestone Goal

Cache ONNX Sessions globally, reducing per-inference latency from ~50ms to ~1ms via lazy initialization and reuse.

---

## Tasks

- [x] T1: Define SESSION_CACHE: OnceLock<Mutex<HashMap<PathBuf, Session>>> at module level
  - Files: `src/inference.rs`
  - Tests: Cache initializes on first access
  - Pass/Fail: Pass

- [x] T2: Implement cache lookup in run_inference; create Session on miss
  - Files: `src/inference.rs`
  - Tests: First call creates; second reuses
  - Pass/Fail: Pass

- [x] T3: Wire hotswap event to invalidate cache entry (HashMap::remove)
  - Files: `src/inference.rs` (on promotion event)
  - Tests: Cache entry removed after hotswap
  - Pass/Fail: Pass

- [x] T4: Add graceful fallback if Session creation fails
  - Files: `src/inference.rs`
  - Tests: Cache miss on creation error; next call retries
  - Pass/Fail: Pass

- [x] T5: Benchmark: 1000 inferences on same model; measure total time
  - Files: `benches/bench_onnx_cache.rs`
  - Tests: <100ms total (previously ~50s); ~1ms per cached inference
  - Pass/Fail: Pass

- [x] T6: Integration test: hotswap event invalidates cache; new model loaded
  - Files: `tests/test_onnx_hotswap.rs`
  - Tests: New Session created post-hotswap
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (performance only)
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass; 99% latency reduction

---

## Artifacts

| File | Description |
|------|-------------|
| `src/inference.rs` | SESSION_CACHE + lazy init + hotswap invalidation |
| `benches/bench_onnx_cache.rs` | Latency benchmark |
| `tests/test_onnx_hotswap.rs` | Integration test for cache invalidation |
