# PRD — Top-20 Unwrap Hotspots

**Doc ID:** M-PRD-101
**Priority:** P0
**Phase scope:** Phase 11 — Track B
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Systematic .unwrap() elimination in top 20 highest-risk sites outside config.rs. Focus on trading-path files: inference.rs, trade_engine.rs, exchange_executor.rs, risk_manager.rs, position_manager.rs. Convert to ?, .unwrap_or_default(), or .ok_or() with context.

---

## Context

Phase 11 Track B prioritizes elimination of unwrap calls in hot trading paths. These files handle order execution, risk assessment, and position tracking—critical paths where panics cause immediate trading halt. Audit identified top 20 unwrap sites; this PRD systematically converts them to Result-based error handling.

---

## Phase Scope

1. **Identify top 20 unwrap sites:** Use grep to find .unwrap() in trading-path files; rank by risk.
2. **Replace with ? operator:** Convert unwraps where error propagation is appropriate.
3. **Use .unwrap_or_default():** For cases where safe default exists.
4. **Add .ok_or() context:** Ensure error context is preserved.
5. **Test each hotspot:** Add unit tests for error cases in each converted file.

---

## Non-goals

- No changes to trading logic or risk calculations
- No performance optimization beyond removing panic overhead
- No new trading features

---

## Interfaces / Contracts

None. Internal unwrap elimination.

---

## Acceptance Criteria

- Top 20 unwrap sites identified and documented
- All 20 sites converted from .unwrap() to ?, .unwrap_or_default(), or .ok_or()
- Zero raw .unwrap() in trading-path files (inference.rs, trade_engine.rs, exchange_executor.rs, risk_manager.rs, position_manager.rs)
- Each converted site has unit test covering error case
- Integration test confirms trading continues gracefully on error

---

## Risks

| Risk | Mitigation |
|------|------------|
| .unwrap_or_default() masks real errors, affecting trading decisions | Log all error paths; review defaults carefully with trading team |
| Missing hotspots in grep search | Manual review of each trading-path file; multiple grep patterns |
| Error propagation changes caller behavior | Ensure all callers in trading loop handle Result properly |

---

## Cross-Repo Work Items

- `[repo: crank]` Safety: trading-path unwrap elimination
