# PRDM1 — Mypy Type Checking: Strict API Annotations

**PRD:** `PRD-P1-PHASE-11-mypy-type-checking-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers configuration of mypy with strict settings, full type annotation of src/mentat/api/app.py (3496 lines), and CI integration for type safety enforcement.

---

## Milestone Goal

Add strict type checking to Mentat API. All public functions in app.py have complete type annotations (parameter types + return types). mypy passes with zero errors. CI enforces type safety.

---

## Tasks

- [ ] T1: Configure mypy in pyproject.toml
  - Files: `pyproject.toml`
  - Tests: Add [tool.mypy] section with strict=True, disallow_untyped_defs=True, etc.
  - Pass/Fail: mypy configuration applied; can run `mypy src/mentat/api/`

- [ ] T2: Audit app.py for missing type annotations
  - Files: `src/mentat/api/app.py`
  - Tests: Run mypy; collect all type errors
  - Pass/Fail: All type errors documented; categorized by complexity

- [ ] T3: Annotate public API functions (priority tier 1: high-traffic functions)
  - Files: `src/mentat/api/app.py`
  - Tests: Add type hints; ensure mypy passes for each function
  - Pass/Fail: Top 30% of functions annotated; mypy errors reduced by 50%

- [ ] T4: Annotate public API functions (priority tier 2: remaining functions)
  - Files: `src/mentat/api/app.py`
  - Tests: Add type hints to all remaining public functions
  - Pass/Fail: All public functions have complete type annotations

- [ ] T5: Resolve mypy errors
  - Files: `src/mentat/api/app.py`, `src/mentat/api/**/*.py`
  - Tests: Fix all mypy errors; use type: ignore only where unavoidable
  - Pass/Fail: mypy returns zero errors; zero type: ignore comments (or documented exceptions)

- [ ] T6: Add type annotations to dependencies
  - Files: `src/mentat/api/`, supporting modules
  - Tests: Add py.typed marker to package (if using stubs)
  - Pass/Fail: mypy understands API types; external type checking works

- [ ] T7: CI integration for mypy
  - Files: `.github/workflows/ci.yml` (or similar)
  - Tests: Add mypy check step; runs on all PRs to main
  - Pass/Fail: CI enforces mypy; badge shows type safety status

- [ ] T8: Documentation and developer guide
  - Files: `CONTRIBUTING.md`, `docs/type-safety.md`
  - Tests: Document type annotation policy; show examples
  - Pass/Fail: Type safety expectations documented for contributors

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: mypy passes with zero errors

---

## Artifacts

| File | Description |
|------|-------------|
| `pyproject.toml` | mypy strict configuration |
| `src/mentat/api/app.py` | Full type annotations for all public functions |
| `.github/workflows/ci.yml` | mypy check in CI pipeline |
| `docs/type-safety.md` | Type safety policy and examples |
