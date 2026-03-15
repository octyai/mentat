# PRDM1 — Randomized Jitter: Thundering Herd Prevention

**PRD:** `PRD-P1-PHASE-10-randomized-jitter-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers replacement of deterministic jitter formula with rand::thread_rng() to prevent synchronized retry spikes when multiple Crank instances fail simultaneously.

---

## Milestone Goal

Desynchronize retry attempts across multiple Crank instances by using randomized jitter, smoothing load on Mentat and reducing cascading failure amplification.

---

## Tasks

- [ ] T1: Audit mentat_client.rs for current jitter formula
  - Files: `src/mentat_client.rs`
  - Tests: Code review identifying jitter calculation
  - Pass/Fail: Current formula documented

- [ ] T2: Add rand dependency to Cargo.toml
  - Files: `Cargo.toml`
  - Tests: Cargo build succeeds with rand crate
  - Pass/Fail: rand crate added and dependency resolves

- [ ] T3: Replace deterministic jitter with rand::thread_rng().gen_range()
  - Files: `src/mentat_client.rs`
  - Tests: Unit test jitter values are randomized; different across calls
  - Pass/Fail: All jitter calculations use rand (no deterministic formula remains)

- [ ] T4: Verify exponential backoff formula unchanged (jitter on top)
  - Files: `src/mentat_client.rs`
  - Tests: Unit test base backoff still exponential; jitter ±range
  - Pass/Fail: Exponential backoff preserved

- [ ] T5: Unit test: Generate 100 jitter values with same backoff_ms; verify all differ
  - Files: `tests/test_jitter.rs`
  - Tests: Assert all 100 values are unique
  - Pass/Fail: Randomness verified

- [ ] T6: Integration test: Spawn 5 mentat_client instances, trigger same failure, capture retry timestamps
  - Files: `tests/test_jitter_desync.rs`
  - Tests: Assert retry timestamps spread across ±backoff_ms range; no synchronized peak
  - Pass/Fail: Load desynchronization verified

- [ ] T7: Test rand seeding behavior (no global seed lock that breaks retry independence)
  - Files: `tests/test_jitter_seeding.rs`
  - Tests: Spawn tasks concurrently; verify each task gets independent randomness
  - Pass/Fail: thread_rng() provides independent streams per thread

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All jitter tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `Cargo.toml` | rand dependency added |
| `src/mentat_client.rs` | Jitter using rand::thread_rng() |
| `tests/test_jitter.rs` | Unit test: jitter randomness |
| `tests/test_jitter_desync.rs` | Integration test: timestamp desynchronization |
| `tests/test_jitter_seeding.rs` | Test: thread_rng independence |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
