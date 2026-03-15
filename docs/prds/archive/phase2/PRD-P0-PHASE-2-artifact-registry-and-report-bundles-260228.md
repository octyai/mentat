# PRD — Mentat Artifact Registry & Report Bundles (Reproducible Research Outputs)

**Doc ID:** M-PRD-ARTIFACTS-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Draft
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- Crank Control renders Mentat artifacts in "Reports > Mentat Artifacts"
- Related Mentat PRDs (this is the base dependency): regime bundles, ruin bundles, plus additional bundles listed below.

## Milestones

- [PRDM1-P0-PHASE-2-artifact-registry-and-report-bundles-260302.md](PRDM1-P0-PHASE-2-artifact-registry-and-report-bundles-260302.md)

---

## 1) Context / Problem

Mentat produces multiple types of research artifacts (trained models, regime analyses, ruin curves, convexity validations, etc.) but lacks a unified bundle format. Each artifact type is currently serialized ad-hoc, making it difficult for Crank and Crank Control to discover and render results consistently. Reproducibility requires hashing datasets, configs, and code — this must be standardized.

---

## 2) Goals

- Standard artifact structure under `artifacts/`:
  - `bundle.json` (metadata + pointers)
  - `report.md` (human summary)
  - `metrics.json`
  - optional datasets (`predictions.parquet`, `labels.parquet`, `fills.parquet`)
- Common metadata:
  - git commit
  - dataset hash
  - feature schema hash
  - training window
  - hyperparameters
  - model artifact hash (if any)

---

## 3) Non-goals

- Real-time artifact streaming (bundles are written after experiment completion)
- Artifact storage backend (S3, GCS) — local filesystem only for now
- Artifact diffing or versioned history (bundles are immutable snapshots)

---

## 4) Required bundle types (must be supported)

These bundles are referenced by existing Crank PRDs and Crank Control UI PRDs:

### A) Backtest realism / execution studies

- `fill_breakdown.json` + `report.md` (cost decomposition by venue/strategy)
- `maker_ttl_calibration.json` + `report.md`

### B) Regimes

- `regime_rules.json`, `transition_matrix.json`, `regime_stats.json`, `labels.parquet`, `report.md`

### C) Ruin

- `ruin_curve.json`, `scenario_bundle.json`, `report.md`

### D) Convexity engine validation

- `convexity_metrics.json` (gamma proxy, skew, tail) + `report.md`

### E) Feature importance

- `feature_importance_bundle.json` + `report.md` + optional tables/parquet

### F) Volatility transition forecasting

- `vol_trans_model.json` + `predictions.parquet` + `report.md`

### G) Cross-venue evaluation (overlay economics)

- `xvenue_metrics.json` + `report.md` + optional `predictions.parquet`

---

## 5) Functional requirements

- FR-1: `ArtifactBundle` schema and writer helpers
- FR-2: CLI command pattern:
  - `mentat run <experiment>` writes a bundle deterministically
- FR-3: Index file:
  - `artifacts/index.json` for UI listing and deep links
- FR-4: Bundle validation:
  - fail closed if required metadata missing

---

## 6) Interfaces / Contracts

- `bundle.json` schema (JSON Schema or Pydantic model) — versioned, backwards-compatible
- `artifacts/index.json` — append-only index listing all bundles
- `GET /api/artifacts` — returns index entries for Crank Control
- Existing `mentat bundle` CLI for model bundles remains unchanged

---

## 7) Acceptance criteria

- Any PRD that references a Mentat output uses the same bundle format.
- Crank Control can list artifacts via `artifacts/index.json` and render `report.md`.
- `validate_bundle` fails closed on missing metadata for any bundle type.

---

## 8) Risks / Open Questions

- Bundle schema versioning: how to handle backwards-incompatible changes? Start with version field in bundle.json.
- Index file concurrency: concurrent writes could corrupt index.json. Acceptable for single-user research; revisit if needed.

---

## 9) Cross-Repo Work Items

- [repo: crank-control] Render `report.md` from Mentat bundles in "Reports > Mentat Artifacts"
- [repo: crank-control] List artifacts from `GET /api/artifacts` endpoint
- [repo: crank] Consume `regime_rules.json` for offline label matching (regime bundle)
