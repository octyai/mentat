# PRDM1 — Resilience Integration Tests: End-to-End Validation

**PRD:** `PRD-P1-PHASE-10-resilience-integration-tests-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers implementation of 5 comprehensive integration tests validating Phase 9–10 resilience features work together without race conditions or state corruption.

---

## Milestone Goal

Verify all resilience mechanisms (retry, circuit breaker, heartbeat, caching, validation) function correctly in integration, ensuring no gaps or interactions cause failures.

---

## Tasks

- [ ] T1: Implement test infrastructure (mock Mentat, mock SSE, mock ONNX)
  - Files: `tests/common/mod.rs`, `tests/common/mock_*.rs`
  - Tests: Mock servers start/stop without hanging
  - Pass/Fail: Test infrastructure ready for use by all 5 tests

- [ ] T2: Test 1 — Client Retry on 5xx
  - Files: `tests/test_resilience_client_retry.rs`
  - Tests: Mock Mentat returns 500, 500, 500, 200; client retries 3x and succeeds
  - Pass/Fail: Backoff timing exponential; success on 4th attempt

- [ ] T3: Test 2 — Circuit Breaker Backoff & Reset
  - Files: `tests/test_resilience_circuit_breaker.rs`
  - Tests: Trigger 5 consecutive failures; circuit opens; wait and retry; circuit closes
  - Pass/Fail: Backoff window observed; circuit resets correctly

- [ ] T4: Test 3 — SSE Heartbeat Reconnect
  - Files: `tests/test_resilience_sse_reconnect.rs`
  - Tests: SSE connects, receives heartbeats, kill connection, verify reconnect, receive new events
  - Pass/Fail: Timeout triggers; reconnect succeeds; events resume

- [ ] T5: Test 4 — ONNX Cache Hit/Miss
  - Files: `tests/test_resilience_onnx_cache.rs`
  - Tests: Load model, first inference (cache miss), subsequent (cache hits)
  - Pass/Fail: Cache miss/hit telemetry logged; latency improvement observed (1st > 40ms, subsequent < 5ms)

- [ ] T6: Test 5 — Config Validation Rejection
  - Files: `tests/test_resilience_config_validation.rs`
  - Tests: Load invalid config (leverage=5.0); startup panics; fix config; startup succeeds
  - Pass/Fail: Invalid config rejected; valid config accepted

- [ ] T7: Add telemetry assertion helpers
  - Files: `tests/common/telemetry.rs`
  - Tests: Helpers to collect and assert telemetry events (retry_attempt, circuit_breaker_open, cache_hit, etc.)
  - Pass/Fail: All tests can assert telemetry correctly

- [ ] T8: Run all 5 tests in sequence; verify no state leakage between tests
  - Files: `tests/test_resilience_*.rs` (all 5)
  - Tests: Run full suite 10x; verify consistent results
  - Pass/Fail: No flakiness; tests pass 100% consistently

- [ ] T9: Document test execution and debugging
  - Files: `docs/TESTING.md` or README
  - Tests: Manual review; test running and debugging clearly explained
  - Pass/Fail: Documentation complete

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All 5 resilience tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `tests/common/mod.rs` | Test infrastructure setup/teardown |
| `tests/common/mock_mentat.rs` | Mock Mentat API server |
| `tests/common/mock_sse.rs` | Mock SSE server |
| `tests/common/mock_onnx.rs` | Mock ONNX model loader |
| `tests/common/telemetry.rs` | Telemetry event collectors and assertions |
| `tests/test_resilience_client_retry.rs` | Retry integration test |
| `tests/test_resilience_circuit_breaker.rs` | Circuit breaker integration test |
| `tests/test_resilience_sse_reconnect.rs` | SSE reconnect integration test |
| `tests/test_resilience_onnx_cache.rs` | ONNX cache integration test |
| `tests/test_resilience_config_validation.rs` | Config validation integration test |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
