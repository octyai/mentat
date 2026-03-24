# Feature Specification: Export & Artifact Bundle System

**Feature Branch**: `005-export`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation via `speckit.sync.backfill`

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

---

## User Scenarios & Testing

### User Story 1 — Export ONNX Model for Crank Deployment (Priority: P0)

As a quant researcher, I want to export a trained sklearn model to ONNX format with a documented feature contract so that Crank can load it for live inference without any Python dependency.

**Acceptance Scenarios**:

1. **Given** a trained LogisticRegression model with N features, **When** I call `export_sklearn_to_onnx()`, **Then** a valid `.onnx` file is created that can be loaded by onnxruntime and produce output of the correct shape.
2. **Given** an exported ONNX model, **When** I inspect the returned `ModelDoc`, **Then** it contains `input_name="float_input"`, `input_shape=[1, N]`, `output_name`, `output_shape`, `signal_mapping`, and `preprocessing` instructions.
3. **Given** an ONNX file and matching `feature_config.json`, **When** I call `validate_onnx_feature_config()`, **Then** it loads the model, verifies feature count matches, runs one inference pass, and returns True.

### User Story 2 — Create Model Bundle with Provenance (Priority: P0)

As a quant researcher, I want to package ONNX + feature config + short doc into a single bundle (directory or ZIP) so that all deployment artifacts are co-located and version-traceable.

**Acceptance Scenarios**:

1. **Given** a model name and artifacts directory containing `{name}.onnx`, `{name}_feature_config.json`, and `{name}_short_doc.md`, **When** I call `create_bundle()`, **Then** all files are copied into the output directory.
2. **Given** optional artifacts exist (`feature_stats.json`, `data_manifest.json`, `manifest.json`, `feature_importance.json`, `cv_report.json`, `calibration_params.json`, `roc_report.json`), **When** I call `create_bundle()`, **Then** they are included automatically.
3. **Given** `as_zip=True`, **When** I call `create_bundle()`, **Then** a ZIP file is created with all artifacts.
4. **Given** `write_bundle_json=True`, **When** I call `create_bundle()`, **Then** a `bundle.json` is written and the bundle is registered in the artifacts index.
5. **Given** `include_lineage=True` and governance service is available, **When** I call `create_bundle()`, **Then** `lineage.json` with the model's lineage chain is included.

### User Story 3 — Write Artifact Bundles with Universal Schema (Priority: P0)

As a module author, I want to write validated artifact bundles using `BundleWriter` so that all bundle types follow the same schema, have provenance metadata, and are indexed for retrieval.

**Acceptance Scenarios**:

1. **Given** a `BundleWriter(output_dir, bundle_type, name)`, **When** I call `add_file()`, `add_json()`, `write_report()`, then `finalize()`, **Then** a `bundle.json` is written with `schema_version`, `bundle_type`, `name`, `created_at`, `git_commit`, `files`, and `metadata_hash`.
2. **Given** the bundle contains an `.onnx` file, **When** `finalize()` runs, **Then** `model_artifact_hash` is set to the SHA-256 of the ONNX file.
3. **Given** `finalize()` completes, **When** the artifacts index is read, **Then** it contains an entry with `(name, bundle_type)` deduplicated — latest entry wins.
4. **Given** a `metadata_hash` is computed, **When** I read `bundle.json`, **Then** the hash covers all fields except `metadata_hash` itself (self-referential exclusion).

### User Story 4 — Validate Artifact Bundles (Priority: P0)

As a deployment pipeline, I want to validate any artifact bundle before consuming it so that malformed or incomplete bundles are rejected (fail closed).

**Acceptance Scenarios**:

1. **Given** a bundle directory, **When** `validate_bundle()` is called, **Then** it checks: (a) `bundle.json` exists and parses to `ArtifactBundle`, (b) `report.md` exists, (c) all `REQUIRED_FILES` for the bundle type are present, (d) `name`, `bundle_type`, `created_at` are non-empty.
2. **Given** any check fails, **When** validation runs, **Then** `BundleValidationError` is raised with a descriptive message.
3. **Given** a valid bundle, **When** validation passes, **Then** the parsed `ArtifactBundle` is returned.

### User Story 5 — Write Short Doc for Crank (Priority: P1)

As a quant researcher, I want to generate a human-readable short doc documenting the model's labeling rule, training periods, signal thresholds, and ONNX contract so that Crank operators understand the deployed model.

**Acceptance Scenarios**:

1. **Given** labeling rule, time ranges, and thresholds, **When** `write_short_doc()` is called, **Then** a Markdown file is written with sections: Labeling rule, Train/val/test periods, Signal thresholds.
2. **Given** optional `model_doc` (ModelDoc), **When** included, **Then** a "Model contract (ONNX)" section documents input/output names, shapes, signal mapping, and preprocessing.
3. **Given** optional `feature_importance`, **When** included, **Then** a "Feature importance" section lists features sorted by absolute coefficient.
4. **Given** optional `model_version`, `position_sizing`, `backtest_scenarios`, `data_symbols`, `cross_validation`, `calibration`, `per_symbol_backtest`, **When** any are provided, **Then** the corresponding sections are added to the short doc.

### User Story 6 — Export Feature Statistics for Drift Monitoring (Priority: P1)

As a drift monitoring system, I want train-set feature statistics (mean, std, quantiles) exported alongside the model so that I can detect distribution shifts in live features.

**Acceptance Scenarios**:

1. **Given** a feature matrix X and feature names, **When** `compute_feature_stats()` is called, **Then** per-feature `mean`, `std`, `q25`, `q50`, `q75` are returned.
2. **Given** `export_feature_stats()` is called, **When** the JSON file is read, **Then** it contains the same stats.
3. **Given** baseline and current feature stats, **When** `compare_feature_stats()` is called, **Then** it returns `per_feature` diffs (`mean_diff`, `std_ratio`, `drift_score`), `overall_drift_score`, and `features` list.
4. **Given** `overall_drift_score > 1.0`, **When** comparison runs, **Then** a warning is logged.

### User Story 7 — Build Regime Analytics Bundles (Priority: P1)

As a regime analyst, I want to run the full regime analytics pipeline (data → indicators → labels → episodes → stats → transitions → report) and produce a validated bundle so that regime artifacts are reproducible and auditable.

**Acceptance Scenarios**:

1. **Given** a data path (Parquet file or directory) and regime definitions JSON, **When** `build_regime_bundle()` is called, **Then** the bundle contains: `regime_rules.json`, `regime_labels.parquet`, `regime_stats.json`, `transition_matrix.json`, `report.md`, `bundle.json`.
2. **Given** exported `regime_rules.json`, **When** loaded by `RegimeEvaluator`, **Then** labels match the original definitions exactly (parity invariant).
3. **Given** a transition matrix, **When** probability rows are summed, **Then** each row sums to ~1.0 (Dirichlet smoothing).
4. **Given** the bundle is built, **When** `validate_bundle()` is called, **Then** it passes for `BundleType.REGIME`.

### User Story 8 — Export Temporal Attention Model to ONNX (Priority: P1)

As a researcher using temporal attention models, I want to export my TemporalAttentionEstimator to ONNX so that it can be served by Crank like any other model.

**Acceptance Scenarios**:

1. **Given** a fitted TemporalAttentionEstimator with Q/K/V/Out weights and scaler, **When** `export_attention_to_onnx()` is called, **Then** an ONNX file is created with graph name matching `model_name`.
2. **Given** the exported ONNX, **When** inspected, **Then** input shape is `[batch, window_length * n_features]` and output shape is `[batch, 2]` (probabilities).
3. **Given** Q/K/V/Out/scaler weights exist, **When** exported, **Then** all weight initializers are present in the ONNX graph.
4. **Given** any weight is `None`, **When** exported, **Then** that initializer is omitted.

### User Story 9 — Export Ensemble Model Bundles (Priority: P1)

As a researcher using ensemble methods, I want to export all base models (and optionally a meta-learner) as ONNX with a config JSON so that Crank can run the full ensemble pipeline.

**Acceptance Scenarios**:

1. **Given** a weighted ensemble with 2 base models, **When** `export_ensemble_bundle()` is called, **Then** each base model is exported as `{estimator}_{index}.onnx` and `ensemble_config.json` contains `method`, `weights`, `feature_names`, `base_models`.
2. **Given** a stacking ensemble with a meta-learner, **When** exported, **Then** `meta_learner.onnx` is created and `ensemble_config.json` includes `meta_learner_onnx`.
3. **Given** a base model export fails, **When** the bundle is built, **Then** the failing model is skipped with a warning log and `n_base_models` reflects only successfully exported models.
4. **Given** the meta-learner export fails, **When** the bundle is built, **Then** `meta_learner_onnx` is omitted from the config.

### User Story 10 — Validate ONNX Opset Compatibility (Priority: P2)

As a deployment engineer, I want to check that an exported ONNX model meets a minimum opset requirement so that I can guarantee compatibility across inference runtimes.

**Acceptance Scenarios**:

1. **Given** an ONNX file, **When** `get_onnx_opset()` is called, **Then** the first opset_import version is returned (or None if unreadable).
2. **Given** `target_opset=14` and model opset >= 14, **When** `validate_onnx_feature_config()` is called, **Then** it returns True.
3. **Given** `target_opset=99` and model opset < 99, **When** validated, **Then** it returns False.

### User Story 11 — CLI Export Operations (Priority: P1)

As a CLI user, I want to validate bundles, create bundles, extract regimes, and run bundle pipelines from the command line so that export operations are scriptable.

**Acceptance Scenarios**:

1. **Given** `mentat validate-bundle --model-name X`, **When** the command runs, **Then** ONNX + feature config are validated and status is printed.
2. **Given** `mentat bundle --model-name X --out /path`, **When** the command runs, **Then** a bundle directory or ZIP is created.
3. **Given** `mentat run-regime --data X --definitions Y --output Z`, **When** the command runs, **Then** a validated regime bundle is produced.
4. **Given** `mentat validate-artifact --path /bundle/dir`, **When** the command runs, **Then** the bundle is validated and metadata is printed.

### User Story 12 — Cross-Module Bundle Builders (Priority: P1)

As a module author in polymarket, kalshi, venues, inference, or features, I want to use the same BundleWriter + validate_bundle infrastructure so that all bundle types follow a consistent schema and validation flow.

**Acceptance Scenarios**:

1. **Given** `build_polymarket_bundle()` completes, **When** the bundle is validated, **Then** it passes for `BundleType.POLYMARKET_EDGE` with `edge_summary.json`.
2. **Given** `build_kalshi_bundle()` completes, **When** validated, **Then** it passes for `BundleType.KALSHI_EDGE`.
3. **Given** `build_venue_bundle()` completes, **When** validated, **Then** it passes for `BundleType.VENUE_EDGE`.
4. **Given** any backtest bundle builder (`build_ruin_bundle`, `build_convexity_bundle`, `build_cross_venue_bundle`, `build_vol_transition_bundle`), **When** complete, **Then** bundles pass validation for their respective types.

---

## Requirements

### Functional Requirements — ONNX Export

- **FR-001**: System MUST export sklearn models (Pipeline or estimator) to ONNX format via `skl2onnx` with configurable opset (default 14).
- **FR-002**: System MUST use `float_input` as the default input tensor name for Crank inference compatibility.
- **FR-003**: System MUST return a `ModelDoc` dataclass with `input_name`, `input_shape`, `output_name`, `output_shape`, `signal_mapping`, and `preprocessing`.
- **FR-004**: System MUST infer output name and shape from the ONNX graph; default to `[1, 1]` if not determinable.
- **FR-005**: System MUST create parent directories for the output path.

### Functional Requirements — ONNX Validation

- **FR-010**: System MUST validate ONNX + feature config by: loading the model via onnxruntime, reading feature_names from the config, running one inference pass with zeros, and verifying shapes match.
- **FR-011**: System MUST optionally check ONNX opset >= `target_opset` (via onnx package).
- **FR-012**: System MUST return False (not raise) if onnxruntime is not installed, files don't exist, or validation fails.
- **FR-013**: `get_onnx_opset()` MUST return None if the onnx package is unavailable or the file is unreadable.

### Functional Requirements — Temporal Attention Export

- **FR-020**: System MUST export TemporalAttentionEstimator to ONNX using `onnx.helper` (not skl2onnx) with graph: reshape → normalize → Q/K/V attention → mean pool → output projection → softmax.
- **FR-021**: Input shape MUST be `[batch, window_length * n_features]` (flattened).
- **FR-022**: Output shape MUST be `[batch, 2]` (2-class probabilities).
- **FR-023**: Weight initializers (W_q, W_k, W_v, W_out, b_out, scaler_mean, scaler_std) MUST be included when non-None, omitted when None.
- **FR-024**: ONNX opset MUST be 13, IR version 7.

### Functional Requirements — Ensemble Export

- **FR-030**: System MUST export each base model as `{estimator}_{index}.onnx` via `export_sklearn_to_onnx`.
- **FR-031**: For stacking ensembles, system MUST export meta-learner as `meta_learner.onnx` with feature names `["base_0", "base_1", ...]`.
- **FR-032**: `ensemble_config.json` MUST contain: `method`, `n_base_models`, `base_models` (with per-model `onnx_file`, `val_accuracy`, `val_f1`), `feature_names`, `val_accuracy`, `val_f1`.
- **FR-033**: For weighted ensembles, config MUST include `weights` array.
- **FR-034**: For stacking with meta-learner, config MUST include `meta_learner_onnx` filename.
- **FR-035**: Failed base model exports MUST be skipped with a warning log; `n_base_models` reflects only successful exports.
- **FR-036**: Failed meta-learner export MUST omit `meta_learner_onnx` from config with a warning log.

### Functional Requirements — Artifact Schema

- **FR-040**: `BundleType` enum MUST define all 18 bundle types: MODEL, BACKTEST_REALISM, REGIME, RUIN, CONVEXITY, FEATURE_IMPORTANCE, VOL_TRANSITION, CROSS_VENUE, STRATEGY_INFERENCE, STRATEGY_ARTIFACT, POLYMARKET_EDGE, PORTFOLIO_ALLOCATION, VENUE_EDGE, AB_TEST, KALSHI_EDGE, ENSEMBLE, WALK_FORWARD, PORTFOLIO_BACKTEST.
- **FR-041**: `REQUIRED_FILES` MUST map each bundle type to its required file list (beyond `bundle.json` and `report.md`).
- **FR-042**: `ArtifactBundle` MUST contain: `schema_version` (default 1), `bundle_type`, `name`, `created_at` (UTC ISO), `git_commit`, `dataset_hash`, `config_hash`, `feature_schema_hash`, `training_window`, `hyperparameters`, `seed`, `model_artifact_hash`, `metadata_hash`, `files`, `extra`.
- **FR-043**: `ArtifactBundle` MUST support `to_dict()` and `from_dict()` roundtrip serialization.
- **FR-044**: `from_dict()` MUST raise `ValueError` for unknown bundle types.

### Functional Requirements — Bundle Writer

- **FR-050**: `BundleWriter.add_file()` MUST copy source file into the bundle directory, supporting optional `dest_name` override.
- **FR-051**: `BundleWriter.add_json()` MUST write JSON data directly into the bundle directory with `indent=2` and `default=str`.
- **FR-052**: `BundleWriter.write_report()` MUST write `report.md` into the bundle directory.
- **FR-053**: `BundleWriter.finalize()` MUST: (a) set `git_commit` from `git rev-parse HEAD`, (b) compute `model_artifact_hash` for any `.onnx` file, (c) compute `metadata_hash` as SHA-256 of bundle.json content (excluding metadata_hash), (d) write `bundle.json`, (e) append to artifacts index.
- **FR-054**: Artifacts index MUST deduplicate entries by `(name, bundle_type)` — latest wins.
- **FR-055**: Index MUST be stored as a JSON array at `{output_dir.parent}/index.json` (default) or at a custom path.
- **FR-056**: Corrupt index files MUST be overwritten with a warning.

### Functional Requirements — Bundle Validator

- **FR-060**: `validate_bundle()` MUST check: (a) path is a directory, (b) `bundle.json` exists and parses, (c) `report.md` exists, (d) all `REQUIRED_FILES` for the type are present, (e) `name`, `bundle_type`, `created_at` are non-empty.
- **FR-061**: Validation MUST fail closed — any check failure raises `BundleValidationError`.
- **FR-062**: Valid bundles MUST return the parsed `ArtifactBundle`.

### Functional Requirements — Model Bundle (`create_bundle`)

- **FR-070**: `create_bundle()` MUST require `{model_name}.onnx`, `{model_name}_feature_config.json`, `{model_name}_short_doc.md` in `artifacts_dir`.
- **FR-071**: System MUST auto-include optional artifacts when present: `_feature_stats.json`, `_data_manifest.json`, `_manifest.json`, `_feature_importance.json`, `_cv_report.json`, `_calibration_params.json`, `_roc_report.json`.
- **FR-072**: `as_zip=None` MUST infer format from output path suffix (`.zip` → ZIP, else directory).
- **FR-073**: `write_bundle_json=True` MUST create a BundleWriter, register files, and finalize with MODEL type.
- **FR-074**: `include_lineage=True` MUST attempt to include `lineage.json` from governance service; failure MUST be silently skipped with debug log.

### Functional Requirements — Short Doc

- **FR-080**: Short doc MUST always contain sections: "Labeling rule", "Train/val/test periods", "Signal thresholds".
- **FR-081**: Optional sections MUST be added when parameters are provided: Version, Data symbols, Cross-validation, Calibration (Platt), Position sizing, Backtest scenarios, Per-symbol backtest, Model contract (ONNX), Feature importance, Extra.
- **FR-082**: Calibration section MUST document the Platt scaling formula: `calibrated_score = 1 / (1 + exp(-(A*raw + B)))`.

### Functional Requirements — Feature Statistics

- **FR-090**: `compute_feature_stats()` MUST validate `X.shape[1] == len(feature_names)` and raise ValueError on mismatch.
- **FR-091**: Per-feature stats MUST include `mean`, `std` (0.0 for NaN/non-positive), and quantile keys (default `q25`, `q50`, `q75`).
- **FR-092**: `compare_feature_stats()` drift score MUST be: `abs(mean_diff) / (std_baseline + 1e-9) + abs(std_ratio - 1.0)`.
- **FR-093**: Overall drift score MUST be the mean of per-feature drift scores.

### Functional Requirements — Regime Export

- **FR-100**: `export_regime_rules()` MUST produce a JSON copy of regime definitions.
- **FR-101**: `export_regime_labels()` MUST produce a Parquet file with `regime_id` and `regime_name` columns.
- **FR-102**: `export_transition_matrix()` MUST produce JSON with `regimes`, `counts`, `probabilities`, and optional `regime_names`.
- **FR-103**: Transition probabilities MUST use Dirichlet (Laplace) smoothing with configurable `alpha_prior` (default 1.0).
- **FR-104**: `extract_episodes()` MUST detect regime boundaries from consecutive regime_id changes and compute duration in days (24h/bar for daily, 4h/bar for sub-daily).
- **FR-105**: `build_regime_bundle()` MUST execute the full pipeline: load data → feature_pipeline → label → episodes → stats → transitions → report → BundleWriter → validate.
- **FR-106**: `generate_regime_report()` MUST contain sections: Summary, Regime Distribution (table), Episode Statistics (table), Transition Probabilities (matrix), Regime Definitions.

---

## Non-Functional Requirements

- **NFR-001**: ONNX export MUST use opset 14 (default) for sklearn models and opset 13 for attention models — matching Crank runtime requirements.
- **NFR-002**: Bundle validation MUST fail closed — no partial acceptance.
- **NFR-003**: All bundle types MUST follow the same schema_version=1 contract.
- **NFR-004**: Metadata hash MUST be deterministic (sorted keys, stable JSON serialization).
- **NFR-005**: Feature statistics MUST use float64 precision for computation (cast from input dtype).

---

## Key Entities

- **ArtifactBundle**: Universal metadata schema for all bundle types. Written as `bundle.json`.
- **BundleType**: Enum of 18 artifact types spanning model, backtest, regime, edge, inference, portfolio.
- **BundleWriter**: Stateful builder that assembles files, writes metadata, and maintains the artifacts index.
- **BundleValidationError**: Exception for fail-closed validation.
- **REQUIRED_FILES**: Per-type file requirements beyond `bundle.json` and `report.md`.
- **ModelDoc**: Crank inference contract: input/output names, shapes, signal mapping, preprocessing.
- **Artifacts Index**: JSON array at `index.json` tracking all bundles with deduplication by `(name, bundle_type)`.

---

## Dependencies

- **Crank (cross-repo)**: Primary consumer of ONNX models, feature configs, and short docs. `float_input` tensor name and opset version are contractual.
- **Spec 004 (Backtest)**: Bundle builders in ruin.py, convexity.py, cross_venue.py, vol_transition.py all use BundleWriter.
- **Spec 003 (Execution)**: retrain_executor uses export as validation gate (model must export + validate before promotion).
- **mentat.pipeline.run**: End-to-end pipeline uses `export_sklearn_to_onnx`, `write_short_doc`, `export_feature_stats`.
- **mentat.features.importance**: Feature importance bundle uses BundleWriter + validate_bundle.
- **mentat.inference.bundle / artifact**: Strategy inference and strategy artifact bundles use BundleWriter.
- **mentat.polymarket.bundle**: Polymarket edge bundle uses BundleWriter.
- **mentat.kalshi.bundle**: Kalshi edge bundle uses BundleWriter.
- **mentat.venues.bundle**: Venue-agnostic bundle uses BundleWriter.
- **mentat.polymarket.portfolio**: Portfolio allocation bundle uses BundleWriter.
- **mentat.api.routes.models**: Feature drift comparison API uses `compare_feature_stats`.

---

## Success Criteria

- **SC-001**: All 18 bundle types can be written, validated, and round-tripped through `ArtifactBundle.to_dict()/from_dict()`.
- **SC-002**: Exported ONNX models load and run successfully in onnxruntime with correct input/output shapes.
- **SC-003**: Regime label parity: labels from exported `regime_rules.json` match originals exactly.
- **SC-004**: Bundle validation rejects incomplete bundles (missing required files) with descriptive errors.
- **SC-005**: Artifacts index correctly deduplicates by `(name, bundle_type)`.
- **SC-006**: Feature drift detection produces correct `drift_score` values for known baseline/current pairs.

---

## Implementation Notes

> These notes capture current implementation details that may or may not belong in the spec long-term.

- `_sha256_file()` reads in 64KB chunks for memory efficiency.
- `_git_commit()` shells out to `git rev-parse HEAD` with a 5s timeout.
- `metadata_hash` is computed from sorted-keys JSON of bundle.json excluding metadata_hash (self-referential exclusion).
- `create_bundle()` appends `_bundle` to single-component output paths to avoid overwriting source files (undocumented edge case).
- `ensemble_export.py` uses a different `export_sklearn_to_onnx` signature than `onnx_export.py` — it passes `scaler` and `feature_names` as kwargs. This suggests the ensemble was written against a different version of the export API (potential inconsistency to review).
- Regime episode extraction handles three time column patterns: named index, `timestamp` column, or integer fallback.
- Laplace smoothing in transition matrix ensures zero-count transitions still have non-zero probability (prevents division by zero in downstream consumers).
- `compare_feature_stats()` uses `1e-9` epsilon to avoid division by zero on zero-std features.
