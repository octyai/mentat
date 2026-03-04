---
name: mentat
description: Python research + backtest + dataset pipelines + model/artifact export to Crank.
version: 1.0
owner: john
priority: enforce-work-tracking
---

# Claude Rules — Mentat

## Source of Truth
Read and follow: `docs/prds/_RULES.md`.

## Repo Identity
Mentat owns research artifacts and contracts consumed by Crank:
- Dataset schemas (Parquet), feature engineering specs, labeling policies
- Training/evaluation pipelines, model selection, ONNX export
- Parity tests and contract drift detection

## Absolute Do / Don’t
### Do
- Treat artifacts as versioned contracts: feature order, normalization, ONNX I/O names.
- Require parity tests when features or labeling changes.
- Keep research outputs reproducible (fixed seeds, logged params, saved configs).

### Don’t
- Don’t change feature vectors or labeling logic without updating contracts + parity tasks.
- Don’t ship a model artifact without an acceptance section that includes PnL/drawdown metrics and robustness checks.

## Documentation Discipline
- All feature work documented in `docs/prds/` using the naming convention.
- Roadmap updated when adding new pipelines, datasets, or model families.
- README only for major installation / run / developer workflow changes.

## Cross-Repo Rule
If Mentat changes anything Crank consumes (features/onnx/config):
- Create/update a PRD in Crank documenting required ingestion changes.
- Link the PRDs bidirectionally.

## Work Tracking Priority
Milestones must include checkboxes for:
- dataset contract changes (if any)
- feature contract changes (if any)
- training + evaluation outputs (metrics table)
- export + ingestion validation
- parity test pass/fail
