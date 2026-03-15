# PRD — Mypy Type Checking

**Doc ID:** M-PRD-103
**Priority:** P1
**Phase scope:** Phase 11 — Track D
**Status:** Pending
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Add [tool.mypy] section to pyproject.toml with strict type checking settings. Add type annotations to public API functions in src/mentat/api/app.py (3496 lines). Run mypy CI check on src/mentat/api/. Fix all type errors found.

---

## Context

src/mentat/api/app.py is the largest file in Mentat codebase (3496 lines) with minimal type annotations. Type safety ensures API contract stability and catches runtime type errors early. Phase 11 requires strict mypy configuration and full annotations on public API.

---

## Phase Scope

1. **Configure mypy:** Add [tool.mypy] to pyproject.toml with strict=True, disallow_untyped_defs=True, etc.
2. **Annotate app.py public API:** Add return types and parameter types to all public functions.
3. **Run mypy on src/mentat/api/:** Execute mypy check; generate error report.
4. **Fix all type errors:** Resolve each mypy error; add type: ignore comments only where unavoidable.
5. **CI integration:** Add `mypy src/mentat/api/` step to CI pipeline.

---

## Non-goals

- No changes to runtime behavior or API logic
- No type annotations on internal utility modules (unless errors arise)
- No performance optimization

---

## Interfaces / Contracts

API type annotations must remain backward-compatible; no contract changes.

---

## Acceptance Criteria

- [tool.mypy] section added to pyproject.toml with strict settings
- All public functions in src/mentat/api/app.py have type annotations (parameter types + return types)
- `mypy src/mentat/api/` passes with zero errors and zero ignored errors
- CI includes mypy check; pipeline enforces type safety
- No type: ignore comments in production code (or documented exceptions only)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Strict mypy prevents use of dynamic typing where intentional | Review each error; document intent; use Protocol or Any sparingly |
| Type annotations make code more verbose | Use concise type syntax; leverage Union and Optional sparingly |

---

## Cross-Repo Work Items

- `[repo: mentat]` Code quality: mypy strict type checking in src/mentat/api/
