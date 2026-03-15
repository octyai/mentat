# PRD — Dead Code Cleanup

**Doc ID:** M-PRD-104
**Priority:** P1
**Phase scope:** Phase 11 — Track D
**Status:** Pending
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Remove empty src/loaders/ directory. Audit codebase for unused imports and modules. Clean Dockerfile prod stage: remove dev dependencies from prod image (currently installs [dev] extras).

---

## Context

Code hygiene reduces maintenance burden and deployment size. Audit found empty src/loaders/ directory, unnecessary dev dependencies in Dockerfile prod image, and potential unused imports. Phase 11 includes cleanup to prepare for Phase 12.

---

## Phase Scope

1. **Remove src/loaders/:** Delete empty directory; verify no imports depend on it.
2. **Audit unused imports:** Use tools (vulture, ruff) to identify unused imports; remove or document.
3. **Audit unused modules:** Check for modules with no callers; verify truly unused before removal.
4. **Clean Dockerfile:** Remove [dev] from pip install in prod stage; keep only [core] or run dependencies.
5. **Test prod image:** Build and run prod image; verify no runtime errors from missing dependencies.

---

## Non-goals

- No changes to API logic or runtime behavior
- No performance optimization
- No new features

---

## Interfaces / Contracts

None. Internal cleanup.

---

## Acceptance Criteria

- src/loaders/ directory removed; git history preserved; no imports fail
- Unused imports removed or documented as required by external consumers
- Unused modules identified and removed (or documented as placeholders)
- Dockerfile prod stage has no [dev] extras; only [core] installed
- Prod image builds successfully; container runs without import/dependency errors

---

## Risks

| Risk | Mitigation |
|------|------------|
| Removing code breaks hidden dependencies | Test prod image thoroughly; manual review of "unused" modules |
| Dockerfile changes break runtime dependencies | List all actual dependencies; test in CI before deployment |

---

## Cross-Repo Work Items

- `[repo: mentat]` Maintenance: dead code cleanup and Dockerfile hygiene
