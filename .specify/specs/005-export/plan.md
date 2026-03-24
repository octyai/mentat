# Implementation Plan: Export & Artifact Bundle System

**Branch**: `005-export` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

The export module is Mentat's universal artifact packaging system. It converts trained models to ONNX format for Crank inference, wraps artifacts in validated bundles with provenance metadata, and maintains a bundle index for retrieval. The module is the contract boundary between Mentat (research/training) and Crank (execution) — every model that goes live passes through this pipeline. Beyond model export, it provides the `BundleWriter` + `validate_bundle` infrastructure consumed by 10+ modules across the codebase for 18 distinct bundle types.

## Technical Context

**Language/Version**: Python 3.12+, skl2onnx, onnx, onnxruntime, NumPy, Pandas
**Primary Dependencies**:
- `skl2onnx` — sklearn → ONNX conversion
- `onnx` — ONNX graph construction (attention export) and opset inspection
- `onnxruntime` — inference validation
- `mentat.features.config` — feature config loading for validation
- `mentat.governance.service` — optional lineage chain for bundles
- `mentat.features.indicators` — feature pipeline for regime bundles
- `mentat.labeling.regimes` — `RegimeEvaluator` for regime labeling

**Performance Goals**: ONNX export < 1s for typical sklearn models. Bundle validation < 100ms. Feature stats computation scales linearly with features × samples.

## Architecture

### Module Structure

```
src/mentat/export/
├── __init__.py              # Re-exports all public APIs (30 lines)
├── artifact_schema.py       # BundleType (18 types), REQUIRED_FILES, ArtifactBundle
├── bundle_writer.py         # BundleWriter — write bundles, maintain index
├── bundle_validator.py      # validate_bundle() — fail-closed validation
├── bundle.py                # create_bundle() — model bundle (dir/ZIP)
├── onnx_export.py           # export_sklearn_to_onnx(), ModelDoc
├── validate_export.py       # validate_onnx_feature_config(), get_onnx_opset()
├── short_doc.py             # write_short_doc() — markdown for Crank
├── feature_stats.py         # compute/export/compare feature statistics
├── regimes.py               # Regime analytics pipeline + bundle builder
├── attention_export.py      # export_attention_to_onnx() — temporal attention
└── ensemble_export.py       # export_ensemble_bundle() — multi-model bundles
```

### Layered Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLI Commands                             │
│  validate-bundle, bundle, run-regime, validate-artifact          │
├─────────────────────────────────────────────────────────────────┤
│                    API Routes (models.py)                        │
│  compare_feature_stats, validate_onnx_feature_config             │
├─────────────────────────────────────────────────────────────────┤
│                 Domain Bundle Builders                           │
│  polymarket, kalshi, venues, inference, features, backtest       │
│  (all use BundleWriter + validate_bundle)                        │
├─────────────────────────────────────────────────────────────────┤
│              Export Core (this module)                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │ ONNX Export   │  │ Bundle System │  │ Supporting Exports    │  │
│  │ onnx_export   │  │ artifact_schema│  │ short_doc            │  │
│  │ attention_exp │  │ bundle_writer │  │ feature_stats        │  │
│  │ ensemble_exp  │  │ bundle_valid  │  │ regimes              │  │
│  │ validate_exp  │  │ bundle.py     │  │                      │  │
│  └──────────────┘  └──────────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### Bundle Lifecycle

```
Training Complete
  │
  v
[1] ONNX Export (onnx_export.py / attention_export.py / ensemble_export.py)
  │ Produces: model.onnx
  │
  v
[2] Feature Config Export (mentat.features.config)
  │ Produces: feature_config.json
  │
  v
[3] Short Doc Generation (short_doc.py)
  │ Produces: short_doc.md
  │
  v
[4] Feature Stats Export (feature_stats.py) [optional]
  │ Produces: feature_stats.json
  │
  v
[5] Bundle Assembly (bundle.py or BundleWriter)
  │ create_bundle() → dir/ZIP with all artifacts
  │ BundleWriter.finalize() → bundle.json + index.json
  │
  v
[6] Validation (bundle_validator.py / validate_export.py)
  │ validate_bundle() → BundleValidationError or ArtifactBundle
  │ validate_onnx_feature_config() → True/False
  │
  v
Deployment (Crank loads ONNX + feature_config)
```

### Bundle Type Taxonomy

```
18 Bundle Types
├── Model Artifacts
│   ├── MODEL — ONNX + feature config + short doc
│   ├── ENSEMBLE — Multi-model ONNX + ensemble_config.json
│   └── STRATEGY_ARTIFACT — Inferred strategy spec + feature mapping
│
├── Edge Analysis
│   ├── POLYMARKET_EDGE — Fair value + edge + classification + quality
│   ├── KALSHI_EDGE — Fee model + edge + classification
│   ├── VENUE_EDGE — Venue-agnostic hypothesis suite
│   └── STRATEGY_INFERENCE — Account stats + hypothesis results
│
├── Backtest Artifacts
│   ├── BACKTEST_REALISM — Fill breakdown
│   ├── AB_TEST — A/B comparison result
│   ├── WALK_FORWARD — Walk-forward optimization results
│   ├── PORTFOLIO_BACKTEST — Portfolio simulation results
│   └── PORTFOLIO_ALLOCATION — Portfolio weights
│
├── Risk & Robustness
│   ├── RUIN — Ruin curve + scenario bundle
│   ├── CONVEXITY — Gamma proxy + tail metrics
│   ├── CROSS_VENUE — Cross-venue evaluation metrics
│   └── VOL_TRANSITION — Transition model + predictions
│
└── Feature & Regime Analysis
    ├── REGIME — Rules + labels + stats + transitions
    └── FEATURE_IMPORTANCE — Per-feature importance + stability
```

### Consumer Map (23 files import from export)

| Consumer Module | What It Uses | Bundle Type |
|----------------|-------------|-------------|
| `pipeline/run.py` | `export_sklearn_to_onnx`, `write_short_doc`, `export_feature_stats` | MODEL |
| `backtest/ruin.py` | BundleWriter, validate_bundle | RUIN |
| `backtest/convexity.py` | BundleWriter, validate_bundle | CONVEXITY |
| `backtest/cross_venue.py` | BundleWriter, validate_bundle | CROSS_VENUE |
| `backtest/vol_transition.py` | BundleWriter, validate_bundle | VOL_TRANSITION |
| `features/importance.py` | BundleWriter, validate_bundle | FEATURE_IMPORTANCE |
| `inference/bundle.py` | BundleWriter, validate_bundle | STRATEGY_INFERENCE |
| `inference/artifact.py` | BundleWriter, validate_bundle | STRATEGY_ARTIFACT |
| `polymarket/bundle.py` | BundleWriter, validate_bundle | POLYMARKET_EDGE |
| `polymarket/portfolio.py` | BundleWriter | PORTFOLIO_ALLOCATION |
| `kalshi/bundle.py` | BundleWriter, validate_bundle | KALSHI_EDGE |
| `venues/bundle.py` | BundleWriter, validate_bundle | VENUE_EDGE |
| `api/routes/models.py` | `compare_feature_stats`, `validate_onnx_feature_config` | — |
| `cli.py` | `create_bundle`, `validate_onnx_feature_config`, `build_regime_bundle`, `validate_bundle` | — |

### Key Design Decisions

1. **Universal bundle schema**: All 18 bundle types share the same `ArtifactBundle` metadata schema (`schema_version=1`). This enables a single `validate_bundle()` function and a unified artifacts index across all domains.

2. **Fail-closed validation**: `validate_bundle()` raises `BundleValidationError` on any check failure. This prevents partially valid bundles from entering the deployment pipeline. The checks are: existence, schema parse, report.md, required files, metadata completeness.

3. **Metadata hash self-exclusion**: `metadata_hash` is computed from all bundle.json fields except `metadata_hash` itself. This provides tamper detection without circular dependency.

4. **Index deduplication by (name, bundle_type)**: When a bundle is re-built, the index entry is replaced (not appended). This keeps the index clean and ensures `latest = truth`.

5. **Git commit auto-capture**: Every `finalize()` captures the current git commit hash. Combined with `dataset_hash`, this provides full provenance for any bundle.

6. **Graceful degradation in ensemble export**: Failed base model exports are skipped (not fatal). This allows partial ensembles to be useful even if one model type doesn't support ONNX conversion.

7. **Laplace smoothing in transition matrix**: Add-alpha prior (default 1.0) ensures no zero-probability transitions. This is critical for downstream consumers (vol_transition.py) that divide by transition probabilities.

8. **Contract boundary with Crank**: The ONNX export uses `float_input` as the default tensor name, opset 14 for sklearn models, and documents input/output shapes in ModelDoc. These are contractual — changing them requires cross-repo coordination.

## Project Structure

```text
src/mentat/export/
    __init__.py              ~30 lines   — re-exports
    artifact_schema.py      ~186 lines   — BundleType, REQUIRED_FILES, ArtifactBundle
    bundle_writer.py        ~203 lines   — BundleWriter + index management
    bundle_validator.py      ~83 lines   — validate_bundle()
    bundle.py               ~122 lines   — create_bundle() (dir/ZIP)
    onnx_export.py           ~77 lines   — export_sklearn_to_onnx, ModelDoc
    validate_export.py       ~76 lines   — validate_onnx_feature_config
    short_doc.py            ~147 lines   — write_short_doc()
    feature_stats.py        ~105 lines   — compute/export/compare stats
    regimes.py              ~411 lines   — regime analytics + bundle builder
    attention_export.py     ~131 lines   — temporal attention ONNX
    ensemble_export.py      ~103 lines   — ensemble bundle

tests/
    test_export.py          ~159 lines   — ONNX, short doc, feature stats
    test_export_regimes.py  ~320 lines   — regime pipeline + parity
    test_attention_export.py ~206 lines  — attention ONNX graph
    test_ensemble_export.py ~235 lines   — ensemble bundle
```

## Dependencies

- **Crank (cross-repo)**: ONNX models + feature_config are the deployment contract.
- **Spec 003 (Execution)**: `retrain_executor.py` uses export as validation gate.
- **Spec 004 (Backtest)**: 4 bundle builders depend on BundleWriter.

## Testing

- **Unit tests**: ~60 tests across 4 test files
- **Critical invariants**: ONNX shape parity, regime label parity (exported rules = original rules), bundle validation (fail closed), transition matrix row sums
- **Attention tests**: Most thorough — 13 tests covering file creation, graph validity, input/output shapes, initializer content, varying dimensions
- **Ensemble tests**: 12 tests covering weighted/stacking, failure handling, config structure
- **Regime tests**: 12 tests covering rules round-trip, label schema, transition matrix, bundle assembly, report sections, parity

## CLI Integration

| Command | Function | Description |
|---------|----------|-------------|
| `validate-bundle` | `_cmd_validate_bundle()` | Validate ONNX + feature config |
| `bundle` | `_cmd_bundle()` | Create model bundle (dir/ZIP) |
| `extract-regimes` | `_cmd_extract_regimes()` | Extract regime episodes + stats |
| `run-regime` | (in analytics) | Build validated regime bundle |
| `validate-artifact` | (in analytics) | Validate any artifact bundle |

## Future Considerations

- `ensemble_export.py` uses a different `export_sklearn_to_onnx` signature (with `scaler` and `feature_names` kwargs) — this should be reconciled with the main export API.
- Bundle index is file-based JSON; for multi-process safety, consider atomic writes or a DB-backed index.
- No bundle versioning beyond `schema_version=1` — if the schema evolves, a migration strategy is needed.
- No bundle size limits or quotas — large ONNX models could create very large bundles.
- Feature stats comparison uses a simple drift score formula; more sophisticated methods (KL divergence, PSI) could be added.
- No Prometheus metrics for export operations (bundle count, export duration, validation failures).
