# PRDM1: Versioning, Registry, Feature Mapping (M-PRD-032)

**Milestone goal:** Add lifecycle status to StrategySpec, build a file-system registry for strategy artifacts, and create a feature mapping bridge for runtime consumption.

## Tasks

- [x] **T1:** Add `status` (draft/validated/active/retired) + `compatibility_version` to StrategySpec. Files: `src/mentat/inference/artifact.py`. Tests: 3. Pass.
- [x] **T2:** `StrategyStatus` enum with transition validation. Files: `src/mentat/inference/artifact.py`. Tests: 2. Pass.
- [x] **T3:** `FeatureMapping` dataclass + `build_feature_mapping()` + `validate_feature_mapping()`. Files: `src/mentat/inference/feature_mapping.py` (new). Tests: 3. Pass.
- [x] **T4:** `StrategyRegistry` class: scan, list, get, update_status. Files: `src/mentat/inference/registry.py` (new). Tests: 4 in `tests/test_strategy_registry.py`. Pass.
- [x] **T5:** Update `build_strategy_artifact_bundle()` to emit `feature_mapping.json`. Files: `src/mentat/inference/artifact.py`. Tests: 1. Pass.
- [x] **T6:** Add `feature_mapping.json` to `REQUIRED_FILES[STRATEGY_ARTIFACT]`. Files: `src/mentat/export/artifact_schema.py`. Tests: 1. Pass.

## Definition of Done

All 6 tasks complete, 14 tests passing, no regressions in existing test suite.
