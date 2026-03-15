# PRD — Resilience Integration Tests

**Doc ID:** M-PRD-092
**Priority:** P1
**Phase scope:** Phase 10 — Track B
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Implement 5 integration tests covering Phase 9–10 resilience features: (1) client retry on 5xx errors; (2) circuit breaker backoff and reset; (3) SSE heartbeat reconnect after timeout; (4) ONNX session cache hit/miss behavior; (5) config validation rejection of invalid values.

---

## Context

Phase 9 and Phase 10 introduce multiple resilience mechanisms (retry, circuit breaker, heartbeat, caching, validation). Each has unit tests, but end-to-end integration tests are needed to verify they work together without race conditions or state corruption.

---

## Phase Scope

1. **Test 1: Client Retry on 5xx**
   - Mock Mentat endpoint: return 500 for first 3 requests, 200 on 4th
   - Assert mentat_client retries and succeeds
   - Verify backoff timing is exponential

2. **Test 2: Circuit Breaker Backoff & Reset**
   - Trigger 5 consecutive failures in promotion poller
   - Assert circuit opens (breaker blocks requests)
   - Wait for backoff window; send successful request
   - Assert circuit closes and requests resume

3. **Test 3: SSE Heartbeat Reconnect**
   - Simulate SSE connection; receive heartbeat events
   - Kill connection (mock network failure)
   - Assert client detects timeout and reconnects
   - Verify new connection receives events

4. **Test 4: ONNX Cache Hit/Miss**
   - Load model into ONNX cache
   - Verify first inference creates session (cache miss telemetry)
   - Subsequent inferences reuse session (cache hit telemetry)
   - Verify latency improvement (1st > 40ms, subsequent < 5ms)

5. **Test 5: Config Validation Rejection**
   - Load config with leverage=5.0 (exceeds max 4.0)
   - Assert startup panics with ConfigError
   - Fix config; verify startup succeeds

---

## Non-goals

- No new resilience features (tests validate Phase 9–10 work)
- No performance benchmarking (integration tests focus on correctness)
- No chaos engineering (single failure scenarios, not cascading failures)

---

## Interfaces / Contracts

Test frameworks: tokio for async, mockito for HTTP mocks, proptest for property testing.

---

## Acceptance Criteria

- 5 integration tests exist in tests/test_resilience_*.rs
- Each test has clear setup, action, assertion
- All tests pass in CI (no flakiness; retry up to 3x if needed)
- Test coverage includes both success and failure paths
- Telemetry assertions verify correct events emitted (retry_attempt, circuit_breaker_open, cache_hit, validation_error)
- Test documentation includes how to run individually: `cargo test test_client_retry_5xx`

---

## Risks

| Risk | Mitigation |
|------|------------|
| Test flakiness due to timing (heartbeat timeout, backoff windows) | Add generous time buffers; use mock clocks (tokio::time::pause) if needed |
| Circuit breaker test difficult to synchronize (multiple threads) | Use barrier/latch for synchronization; ensure deterministic failure timing |
| ONNX cache latency measurements vary; hard to assert < 5ms | Use median of 10 runs; accept ±20% variance |

---

## Cross-Repo Work Items

- `[repo: crank]` Integration tests for client retry, circuit breaker, SSE reconnect, ONNX cache, config validation in tests/ directory
