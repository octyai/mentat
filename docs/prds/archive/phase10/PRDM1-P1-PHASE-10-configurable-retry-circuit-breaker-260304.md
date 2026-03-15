# PRDM1 — Configurable Retry & Circuit Breaker: Move Constants to Config

**PRD:** `PRD-P1-PHASE-10-configurable-retry-circuit-breaker-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers moving hardcoded retry and circuit breaker constants from code into MlConfig, allowing operators to tune resilience behavior without recompilation.

---

## Milestone Goal

Enable runtime configuration of all retry and circuit breaker parameters, allowing operators to tune behavior for different deployment environments (low-latency venues, high-throughput venues, different network conditions).

---

## Tasks

- [ ] T1: Add retry fields to AppConfig/MlConfig struct
  - Files: `src/config.rs`
  - Tests: Unit test loads config with retry fields; values accessible
  - Pass/Fail: Config struct extended with max_retries, base_backoff_ms, max_backoff_s fields

- [ ] T2: Add circuit breaker fields to AppConfig/MlConfig struct
  - Files: `src/config.rs`
  - Tests: Unit test loads config with circuit breaker fields; values accessible
  - Pass/Fail: Config struct extended with circuit_breaker_max_consecutive_failures field

- [ ] T3: Add validation bounds for retry fields in AppConfig::validate()
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (max_retries=5), invalid (max_retries=0, negative)
  - Pass/Fail: Bounds enforced; validation passes/fails correctly

- [ ] T4: Add validation bounds for circuit breaker fields in AppConfig::validate()
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (max_failures=5), invalid (max_failures=0, >100)
  - Pass/Fail: Bounds enforced

- [ ] T5: Update mentat_client.rs to read retry constants from config
  - Files: `src/mentat_client.rs`
  - Tests: Unit test spawns client with different config; verifies backoff calculation uses config values
  - Pass/Fail: All retry constants read from config (no hardcoded const)

- [ ] T6: Update inference.rs (promotion poller) to read circuit breaker constants from config
  - Files: `src/inference.rs`
  - Tests: Unit test spawns poller with different config; verifies circuit breaker uses config values
  - Pass/Fail: All circuit breaker constants read from config

- [ ] T7: Add config file example with recommended defaults
  - Files: `config.example.toml` or `config.yaml.example`
  - Tests: Example config loads without errors; passes validation
  - Pass/Fail: Example config complete and correct

- [ ] T8: Create integration test: load config with custom retry values, verify mentat_client respects them
  - Files: `tests/test_config_retry.rs`
  - Tests: Mock Mentat, trigger failures, measure retry backoff, compare to config values
  - Pass/Fail: Backoff matches config; retry count matches max_retries

- [ ] T9: Create integration test: load config with custom circuit breaker values, verify promotion poller respects them
  - Files: `tests/test_config_circuit_breaker.rs`
  - Tests: Trigger failures, measure circuit breaker timeout, compare to config
  - Pass/Fail: Circuit breaker behavior matches config

- [ ] T10: Document retry and circuit breaker configuration in README
  - Files: `docs/CONFIG.md` or README
  - Tests: Manual review; all fields documented with examples and rationale
  - Pass/Fail: Documentation complete and clear

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All config tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/config.rs` | MlConfig fields: max_retries, base_backoff_ms, max_backoff_s, max_consecutive_failures |
| `src/mentat_client.rs` | Reads retry config instead of hardcoded const |
| `src/inference.rs` | Reads circuit breaker config instead of hardcoded const |
| `config.example.toml` | Example configuration with retry/circuit breaker fields |
| `tests/test_config_retry.rs` | Integration test for retry config |
| `tests/test_config_circuit_breaker.rs` | Integration test for circuit breaker config |
| `docs/CONFIG.md` | Configuration documentation |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
