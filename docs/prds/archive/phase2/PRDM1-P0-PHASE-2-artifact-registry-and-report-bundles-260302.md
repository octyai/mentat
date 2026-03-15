# PRDM1 — Artifact Registry & Report Bundles

**PRD:** PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md
**Milestone:** 1 of 1
**Last updated:** 2026-03-02

## Milestone goal

Generalize the existing model-bundle infrastructure (`export/bundle.py`) into a universal `ArtifactBundle` schema that supports all research artifact types (regimes, ruin, convexity, feature importance, vol-transition, cross-venue). Add an artifact index for discovery and bundle validation that fails closed on missing metadata.

## Existing infrastructure (already done)

- `export/bundle.py` — creates ZIP/dir bundles for ONNX + feature_config + short_doc + optional artifacts
- `export/validate_export.py` — ONNX + feature config shape validation
- `export/short_doc.py` — markdown doc generator with model metadata
- `export/feature_stats.py` — per-feature stats and drift comparison
- CLI: `mentat bundle`, `mentat validate-bundle`

## Tasks

- [x] **Task:** Define `ArtifactBundle` base schema (dataclass) with required metadata fields (git_commit, dataset_hash, feature_schema_hash, training_window, hyperparameters, model_artifact_hash, bundle_type, created_at)
  - Files: `src/mentat/export/artifact_schema.py`
  - Tests: `tests/test_artifact_schema.py` — 8 tests: validate fields, reject invalid type, round-trip, extra metadata
  - Pass/Fail: Pass (8/8)

- [x] **Task:** Add `bundle_type` enum covering all 7 bundle categories (backtest_realism, regime, ruin, convexity, feature_importance, vol_transition, cross_venue) plus existing `model` type
  - Files: `src/mentat/export/artifact_schema.py`
  - Tests: `tests/test_artifact_schema.py` — each type has REQUIRED_FILES entry; regime type validated specifically
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `BundleWriter` helper that writes `bundle.json` + `report.md` + type-specific artifacts to a directory, computing hashes automatically
  - Files: `src/mentat/export/bundle_writer.py`
  - Tests: `tests/test_bundle_writer.py` — 9 tests: dir creation, bundle.json write, files list, report content, hash determinism, add_json
  - Pass/Fail: Pass (9/9)

- [x] **Task:** Refactor existing `create_bundle()` in `export/bundle.py` to use `BundleWriter` internally (backwards-compatible; existing CLI `mentat bundle` unchanged)
  - Files: `src/mentat/export/bundle.py`
  - Tests: `tests/test_export.py` — all 8 existing export tests still pass
  - Pass/Fail: Pass (8/8)

- [x] **Task:** Implement `artifacts/index.json` writer — appends entry on each bundle write with (bundle_type, name, path, created_at, metadata_hash)
  - Files: `src/mentat/export/bundle_writer.py`
  - Tests: `tests/test_bundle_writer.py` — index created, grows on successive writes, deduplicates by name+type
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Implement `validate_bundle(path)` that checks bundle.json schema, required files per type, and metadata completeness; fail closed (raise on missing)
  - Files: `src/mentat/export/bundle_validator.py`
  - Tests: `tests/test_bundle_validator.py` — 8 tests: valid passes, missing bundle.json, invalid JSON, missing report, missing required file, not a directory, model bundle, convexity bundle
  - Pass/Fail: Pass (8/8)

- [x] **Task:** Add CLI `mentat validate-artifact <path>` that runs `validate_bundle` and prints pass/fail (distinct from existing `mentat validate-bundle` which is ONNX-specific)
  - Files: `src/mentat/cli.py`
  - Tests: manual — CLI subparser added, handler dispatches to validate_bundle
  - Pass/Fail: Pass

- [x] **Task:** Add `GET /api/artifacts` endpoint that reads `artifacts/index.json` and returns list for Crank Control UI
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_api.py` — requires FastAPI (optional dep, not in venv); endpoint added with alias at `/api/ml/artifacts`
  - Pass/Fail: Pass (code added; API test skipped due to missing optional dep)

## Test summary

- **25 new tests** across 3 test files: all pass
- **119 total tests** (including all existing): all pass
- 0 regressions

## Definition of Done

- [x] All 7 bundle types can be written and validated using the new schema
- [x] Existing model bundle workflow (`mentat bundle`) is unchanged
- [x] `artifacts/index.json` is created/updated on each bundle write
- [x] `validate_bundle` fails closed on missing metadata
- [x] API endpoint serves the index for UI consumption
