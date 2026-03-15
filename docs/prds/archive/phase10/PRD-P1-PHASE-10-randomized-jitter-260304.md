# PRD — Randomized Jitter

**Doc ID:** M-PRD-091
**Priority:** P1
**Phase scope:** Phase 10 — Track B
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Replace deterministic jitter formula in mentat_client.rs exponential backoff with `rand::thread_rng()` to prevent thundering herd: when multiple Crank instances hit retry backoff simultaneously, randomized jitter desynchronizes their retry attempts, reducing peak load on Mentat.

---

## Context

Phase 9 introduced exponential backoff with jitter to mentat_client.rs. Current implementation uses a deterministic formula (e.g., `backoff_ms + (backoff_ms % 17)`), which is predictable. If multiple Crank instances fail the same Mentat request at the same timestamp, they all compute the same jitter value and retry in lockstep (thundering herd). This creates synchronized load spikes on Mentat, amplifying cascading failures.

Randomized jitter desynchronizes retries across instances, smoothing load.

---

## Phase Scope

1. **Replace jitter formula:** Change from deterministic formula to `rand::thread_rng().gen_range(0..backoff_ms)`
2. **Add rand dependency:** Include `rand` crate if not already present (check Cargo.toml)
3. **Preserve exponential backoff:** Jitter is applied on top of exponential backoff, not replacing it
4. **Test:** Unit test confirms jitter values vary across calls; integration test verifies multiple instances desynchronize

---

## Non-goals

- No changes to exponential backoff formula itself (base 2, up to max_backoff_s)
- No cryptographically secure randomness (thread_rng is sufficient for load balancing)
- No configuration of jitter behavior (always fully randomized)

---

## Interfaces / Contracts

**Jitter formula change:**

Before:
```rust
let jitter_ms = backoff_ms + (backoff_ms % 17);
```

After:
```rust
let jitter_ms = backoff_ms + rand::thread_rng().gen_range(0..backoff_ms);
```

Result: Retry timestamp varies by ±backoff_ms around base exponential backoff.

---

## Acceptance Criteria

- mentat_client.rs imports rand crate
- All jitter calculations use rand::thread_rng().gen_range()
- No deterministic jitter formulas remain (grep confirms)
- Unit test: Call jitter calculation 100 times with same backoff_ms; assert all 100 values differ
- Integration test: Spawn 5 mentat_client instances, trigger same failure, capture retry timestamps; assert timestamps spread across ±backoff_ms range (no synchronized peak)
- Cargo.toml includes rand dependency

---

## Risks

| Risk | Mitigation |
|------|------------|
| rand dependency adds external supply chain risk | Vet rand crate; use stable MSRV-compatible version |
| thread_rng not sufficient entropy; still predictable | For this use case (load spreading), thread_rng is adequate; no crypto guarantees needed |
| Jitter increases tail latency (some retries delayed longer) | Jitter is bounded by backoff_ms, which is already exponential; acceptable trade-off for load smoothing |

---

## Cross-Repo Work Items

- `[repo: crank]` Replace deterministic jitter with rand::thread_rng() in mentat_client.rs
