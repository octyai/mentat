# PRD — ONNX Session Caching & Lazy Initialization

**Doc ID:** M-PRD-079
**Priority:** P0
**Phase scope:** Phase 9 — Track A
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Cache ONNX Sessions per model path using `OnceLock<Mutex<HashMap<PathBuf, Session>>>`. On model hotswap, invalidate the cached session for that path. Reduce per-inference Session creation overhead from ~50ms to ~1ms via lazy initialization and reuse.

---

## Context

Phase 8 added ONNX inference hot-swapping to support promotion events. Currently, run_inference creates a new Session on every call. ONNX Session creation is expensive (~50ms on CPU) due to graph compilation and memory allocation. For high-frequency inference (promotion checks, execution gating), this adds unacceptable latency. Caching Sessions per model path, with invalidation on hotswap, eliminates redundant creation.

---

## Phase Scope

1. **Session cache:** Global OnceLock<Mutex<HashMap<PathBuf, Session>>>
2. **Lazy creation:** On cache miss, create Session and insert; on hit, return reference
3. **Hotswap invalidation:** When promotion.decided event arrives, remove cached Session for old model path
4. **Thread-safe access:** Mutex guards HashMap; Sessions are Send+Sync
5. **Fallback:** If Session creation fails, fall through without caching (graceful degradation)

---

## Non-goals

- No pre-warming or batch session creation
- No TTL-based cache eviction (rely on hotswap invalidation)
- No monitoring metrics (added as nice-to-have in observability layer)

---

## Interfaces / Contracts

None. Internal optimization.

---

## Acceptance Criteria

- SESSION_CACHE defined as OnceLock<Mutex<HashMap>> at module level
- First call to run_inference(model_path) creates Session; subsequent calls reuse
- Per-inference latency reduced from ~50ms to ~1ms for cached Sessions
- Hotswap event triggers HashMap::remove(old_path)
- Benchmark: 1000 inferences on same model, measured latency <100ms total (previously ~50s)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Stale Session if model file changes without hotswap event | By design: hotswap is the invalidation mechanism; model files are immutable in production |
| Memory growth if new models added without cleanup | Phase 9 doesn't auto-add models; hotswap explicitly removes old sessions |
| Mutex contention on high-QPS inference | Sessions are Send, not shared; only HashMap lookup is locked (~microseconds) |

---

## Cross-Repo Work Items

- `[repo: crank]` Session cache in inference.rs::run_inference
