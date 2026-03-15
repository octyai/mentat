# PRD — Kelly Criterion & CVaR Trading Loop Wiring

**Doc ID:** M-PRD-080
**Priority:** P1
**Phase scope:** Phase 9 — Track C
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Wire existing `check_kelly_cap` and `check_tail_risk_gate` functions (currently dead code in trade_engine.rs) into the execution path. Gated by feature flags `mentat_kelly_enabled` and `mentat_tail_risk_enabled`. When enabled, sizes are capped at Kelly criterion and trades are gated by CVaR position limits.

---

## Context

Phase 8 added Kelly criterion and tail risk calculations as Mentat APIs but Crank does not call them. The trade_engine.rs has unused functions check_kelly_cap and check_tail_risk_gate. Enabling these guards prevents over-leveraging and portfolio blow-up. Feature flags allow gradual rollout: test in simulation first, then enable in production.

---

## Phase Scope

1. **Feature flags:** Add `mentat_kelly_enabled` and `mentat_tail_risk_enabled` to Cargo.toml features
2. **Kelly wiring:** In spawn_book_handler_with_snapshot, before placing trade, call check_kelly_cap(proposed_size) → returns capped_size
3. **CVaR gating:** Before trade execution, call check_tail_risk_gate(position, cvar_limit) → true/false gate
4. **Conditional logic:** Wrap calls in `#[cfg(feature = "mentat_kelly_enabled")]` blocks

---

## Non-goals

- No new API endpoints (APIs exist in Mentat from Phase 8)
- No changes to position sizing logic (Kelly/CVaR are caps, not primary drivers)
- No monitoring or alerting (covered by observability layer)

---

## Interfaces / Contracts

None. Internal trade gating.

---

## Acceptance Criteria

- Feature flags `mentat_kelly_enabled` and `mentat_tail_risk_enabled` exist in Cargo.toml
- Trade execution calls check_kelly_cap before size validation
- Trade gating calls check_tail_risk_gate before order placement
- With flags disabled, trade flow is unchanged (backward compatible)
- Integration test with both flags enabled: proposed size is capped, CVaR trades are gated

---

## Risks

| Risk | Mitigation |
|------|------------|
| Kelly cap too aggressive; position sizes become micro | Start with flag disabled; monitor metrics in staging |
| CVaR gate too strict; legitimate trades rejected | Test gate parameters in simulation before production |

---

## Cross-Repo Work Items

- `[repo: crank]` Kelly/CVaR wiring in spawn_book_handler_with_snapshot and trade_engine.rs
