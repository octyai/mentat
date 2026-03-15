# PRD — Auth Header TODO Resolution

**Doc ID:** M-PRD-086
**Priority:** P2
**Phase scope:** Phase 9 — Track G
**Status:** Complete
**Owner:** Crank-Control
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Resolve TODO comment at `lib/copytradeProxy.ts:130` regarding missing auth header. Document the intended auth mechanism and replace TODO with a clear comment explaining the current placeholder and future direction.

---

## Context

Phase 8 added copytradeProxy.ts for copy-trading integration but a TODO was left at line 130 concerning auth headers. This TODO creates uncertainty about whether auth is implemented, planned, or out of scope. Phase 9 resolves the ambiguity with explicit documentation.

---

## Phase Scope

1. **Locate TODO:** Read copytradeProxy.ts:130 and surrounding context
2. **Document intent:** Write clear comment describing auth mechanism (e.g., "Bearer token from /auth/login", "API key from env", etc.)
3. **Placeholder status:** Explain if auth is stubbed for Phase 9 or deferred to Phase 10+
4. **Replace TODO:** Remove TODO line; add detailed comment with decision and future plan

---

## Non-goals

- No auth implementation (that's Phase 10+)
- No API changes

---

## Interfaces / Contracts

None. Documentation only.

---

## Acceptance Criteria

- TODO comment at copytradeProxy.ts:130 is removed
- Replacement comment explains auth mechanism and status
- No other TODOs in copytradeProxy.ts
- File compiles without warnings

---

## Risks

| Risk | Mitigation |
|------|------------|
| Ambiguity remains after documentation | Ask product/security team for explicit auth plan before committing comment |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Documentation in lib/copytradeProxy.ts
