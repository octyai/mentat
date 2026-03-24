# Tasks: 005-export

## Review Backfilled Spec

- [ ] **TASK-005-001**: Review 12 user stories for accuracy — confirm all reflect intended behavior, not just current implementation. Pay special attention to the Crank contract (opset, input_name, feature_config format).
- [ ] **TASK-005-002**: Verify `ensemble_export.py` API consistency — it calls `export_sklearn_to_onnx(model, scaler, feature_names=..., output_path=..., model_name=...)` but `onnx_export.py` defines `export_sklearn_to_onnx(model, num_features, path, ...)`. Confirm whether ensemble uses a patched version or if there is an API mismatch.
- [ ] **TASK-005-003**: Confirm default opset values are intentional — opset 14 for sklearn (onnx_export.py) vs opset 13 for attention (attention_export.py). Verify Crank supports both.
- [ ] **TASK-005-004**: Review whether `create_bundle()` lineage integration (governance service) should be documented as a hard dependency or remain optional.
- [ ] **TASK-005-005**: Mark spec status as "Draft" or "Approved" after review.

## Identified Gaps (from backfill analysis)

- [ ] **TASK-005-010**: **Missing test coverage for bundle_writer.py** — no dedicated test for BundleWriter. Tests for other modules (regime, etc.) exercise it indirectly, but there are no direct tests for: `add_file()`, `add_json()`, `write_report()`, `finalize()`, metadata_hash computation, index deduplication, corrupt index handling, custom index path. Priority: P1 (BundleWriter is used by 12+ modules).
- [ ] **TASK-005-011**: **Missing test coverage for bundle_validator.py** — no dedicated test file. Validation is tested indirectly via regime bundle tests, but there are no tests for: missing bundle.json, invalid JSON, unknown bundle_type, missing report.md, missing required files per type, empty name/type/created_at. Priority: P1 (validator is the quality gate for all bundles).
- [ ] **TASK-005-012**: **Missing test coverage for bundle.py (create_bundle)** — no tests for: directory creation, ZIP creation, optional artifact inclusion, `write_bundle_json=True`, `include_lineage=True`, missing artifact error, `as_zip` inference. Priority: P1 (primary model bundle creation path).
- [ ] **TASK-005-013**: **Missing test coverage for artifact_schema.py** — no direct tests for: `ArtifactBundle.to_dict()`, `from_dict()` roundtrip, unknown bundle_type error, all 18 BundleType values, REQUIRED_FILES completeness. Priority: P2.
- [ ] **TASK-005-014**: **Missing test coverage for short_doc.py** — partially tested (3 tests), but missing coverage for: `cross_validation` section, `calibration` section, `per_symbol_backtest` section, `data_symbols` section, `backtest_scenarios` section. Priority: P2.
- [ ] **TASK-005-015**: **Missing test coverage for regimes.py analytics functions** — `extract_episodes()`, `compute_persistence_stats()`, `compute_transition_matrix()`, `export_regime_artifacts()` have no direct unit tests (only tested through `build_regime_bundle()`). Priority: P2.
- [ ] **TASK-005-016**: **No API route tests for export** — `api/routes/models.py` uses `compare_feature_stats` and `validate_onnx_feature_config` but no API-level tests exercise these endpoints. Priority: P2.
- [ ] **TASK-005-017**: **No Prometheus metrics** — the export module has no Prometheus counters for: bundle creation count, validation pass/fail, ONNX export duration, drift detection scores. Priority: P3.
- [ ] **TASK-005-018**: **Bundle index has no concurrency safety** — `_append_index()` uses read-modify-write on a JSON file with no locking. Concurrent bundle builds could corrupt the index. Priority: P3 (currently single-process usage).
- [ ] **TASK-005-019**: **ensemble_export.py API signature mismatch** — calls `export_sklearn_to_onnx(model, scaler, feature_names=..., output_path=..., model_name=...)` but the actual function signature is `export_sklearn_to_onnx(model, num_features, path, *, input_name, target_opset)`. Either the ensemble is broken or there's a monkey-patched variant. Priority: P1 (may indicate dead code or runtime error).

## Cross-Spec Dependencies

- [ ] **TASK-005-020**: Validate ONNX tensor name contract with Crank — `float_input` (default) must match Crank's `inference.rs` input tensor name. Cross-reference with Crank repo.
- [ ] **TASK-005-021**: Ensure all 18 BundleType values have corresponding REQUIRED_FILES entries — verify no bundle type is missing from the map (currently all 18 are present).
- [ ] **TASK-005-022**: Coordinate `schema_version` evolution strategy with Crank — if ArtifactBundle schema changes, both repos need migration support.
- [ ] **TASK-005-023**: Verify backtest bundle types (RUIN, CONVEXITY, CROSS_VENUE, VOL_TRANSITION, WALK_FORWARD, PORTFOLIO_BACKTEST) match Spec 004 expectations (cross-reference TASK-004-021).
