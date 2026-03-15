# PRDM1 — Dead Code Cleanup: Repository Hygiene

**PRD:** `PRD-P1-PHASE-11-dead-code-cleanup-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers removal of empty src/loaders/ directory, audit for unused imports and modules, and Dockerfile optimization (remove dev dependencies from prod stage).

---

## Milestone Goal

Clean repository of dead code and unnecessary dependencies. Remove empty directories, unused modules/imports. Dockerfile prod stage has no dev dependencies; deployment size optimized.

---

## Tasks

- [ ] T1: Identify src/loaders/ directory and verify it is empty
  - Files: `src/loaders/`
  - Tests: List directory contents; confirm no files
  - Pass/Fail: src/loaders/ is empty directory

- [ ] T2: Check for imports depending on src/loaders/
  - Files: `src/**/*.py`
  - Tests: grep -r "from.*loaders" src/
  - Pass/Fail: No imports depend on loaders; safe to delete

- [ ] T3: Remove src/loaders/ directory
  - Files: git rm -r src/loaders/
  - Tests: Compile check; no import errors
  - Pass/Fail: src/loaders/ removed; git commit created

- [ ] T4: Audit unused imports
  - Files: `src/**/*.py`
  - Tests: Use vulture or ruff to identify unused imports
  - Pass/Fail: Unused imports identified; documented in spreadsheet

- [ ] T5: Remove unused imports
  - Files: `src/**/*.py`
  - Tests: Compile check; tests pass
  - Pass/Fail: All dead imports removed; no functionality lost

- [ ] T6: Audit unused modules
  - Files: `src/**/*.py`
  - Tests: Check for modules with zero callers; verify truly unused
  - Pass/Fail: Unused modules identified; confirmed safe to remove

- [ ] T7: Clean Dockerfile prod stage
  - Files: `Dockerfile`
  - Tests: Review pip install line; remove [dev] extras from prod stage
  - Pass/Fail: Prod stage installs only [core] or runtime dependencies

- [ ] T8: Test prod image
  - Files: `Dockerfile`
  - Tests: docker build -t mentat-prod . --target prod; docker run mentat-prod
  - Pass/Fail: Prod image builds; runs without import/dependency errors

- [ ] T9: Verify prod image has no dev dependencies
  - Files: `Dockerfile`
  - Tests: docker run mentat-prod pip list | grep dev-tool (should be empty)
  - Pass/Fail: Prod image contains only necessary dependencies; deployment size reduced

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: Prod image runs without errors

---

## Artifacts

| File | Description |
|------|-------------|
| `src/loaders/` | Removed (was empty) |
| `src/**/*.py` | Unused imports removed |
| `Dockerfile` | Prod stage cleaned; no [dev] extras |
| `docs/dead-code-audit.csv` | Inventory of removed code |
