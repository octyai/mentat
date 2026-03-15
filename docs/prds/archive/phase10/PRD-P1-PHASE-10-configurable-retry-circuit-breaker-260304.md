# PRD — Configurable Retry & Circuit Breaker

**Doc ID:** M-PRD-090
**Priority:** P1
**Phase scope:** Phase 10 — Track B
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Move hardcoded retry and circuit breaker constants from mentat_client.rs and book_handler.rs into MlConfig: MAX_RETRIES, BASE_BACKOFF_MS, MAX_CONSECUTIVE_FAILURES, MAX_BACKOFF_S. Allow operators to tune resilience behavior without code recompilation.

---

## Context

Phase 9 introduced client retry backoff (mentat_client.rs) and promotion poller circuit breaker (inference.rs) with hardcoded constants. These were optimized for development but may not suit all deployment environments (low-latency vs. high-throughput venues, different network conditions). Operators need to tune retry and circuit breaker behavior via config without modifying code.

---

## Phase Scope

1. **Move constants to MlConfig:** Add fields to AppConfig (or new RetryConfig substruct): max_retries, base_backoff_ms, max_backoff_s, max_consecutive_failures
2. **Update mentat_client.rs:** Read retry constants from MlConfig instead of hardcoded const
3. **Update inference.rs (promotion poller):** Read circuit breaker constants from MlConfig instead of hardcoded const
4. **Add config validation:** Bounds check all retry/circuit breaker fields in AppConfig::validate()
5. **Test:** Unit tests for each field; integration test reloads config with different retry behavior

---

## Non-goals

- No changes to retry/circuit breaker algorithm (backoff formula, circuit state machine remain same)
- No hot-reload (config is read once at startup)
- No per-request override (all requests use same config)

---

## Interfaces / Contracts

**MlConfig additions (TOML/JSON):**

```
[ml]
# Mentat client retry config
max_retries = 5
base_backoff_ms = 100
max_backoff_s = 60

# Promotion poller circuit breaker config
circuit_breaker_max_consecutive_failures = 5
```

---

## Acceptance Criteria

- MlConfig contains max_retries, base_backoff_ms, max_backoff_s, circuit_breaker_max_consecutive_failures fields
- mentat_client.rs reads all retry constants from MlConfig at task spawn time
- inference.rs (promotion poller) reads circuit breaker constants from MlConfig at task spawn time
- AppConfig::validate() enforces bounds on all retry/circuit breaker fields
- Integration test: Load config with max_retries=10; verify mentat_client respects it (mock 9 failures then success)
- Integration test: Load config with max_consecutive_failures=3; verify circuit breaker opens after 3 failures
- No hardcoded const values remain (grep returns only config field names)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Operator sets invalid config (e.g., max_retries=0), breaks retry logic | Validation bounds documented; default values provided |
| Config changes require restart | Document startup ceremony in runbook; no runtime config reload in Phase 10 |
| Different operators use different values; inconsistent behavior | Publish runbook with recommended settings for common deployment profiles |

---

## Cross-Repo Work Items

- `[repo: crank]` Move retry and circuit breaker constants to MlConfig; update mentat_client.rs and inference.rs to read from config
