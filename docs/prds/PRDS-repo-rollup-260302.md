# PRDS — Mentat Repo Rollup

**Last updated:** 2026-03-02

---

## Completed phases

| Phase | Scope | Status |
|-------|-------|--------|
| Phase 1 | Research Application: data/schema, features, labeling, training, backtesting, ONNX export | Done |
| Phase 1.5 | Polish & Crank parity: latency snapshots, validate-export, slippage, parity script | Done |
| Future v1 | Parity testing guide, regressor support, configurable feature list | Done |
| Future v2 / Backlog | Data ingestion, feature engineering, training/validation, backtesting, export/artifacts, APIs, DX | Done |
| Next steps | Drift API, metrics endpoint | Done |
| Phase 2 prep | API contract, ML service surface, artifacts | Done |
| Phase 2 support | Model CRUD, OpenAPI, pagination, upload limits, discovery, integration docs, env, dotenv | Done |

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Active PRDs (Phase 2 — Strategy Inference & Bundles)

All PRDs updated with required sections (Phase scope, Non-goals, Risks, Cross-repo work items).

| File | Priority | Description | Milestones | Status |
|------|----------|-------------|------------|--------|
| `PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md` | P0 | Standardized artifact bundle schema, index, and writer helpers | PRDM1 (8/8 done) | **Complete** |
| `PRD-P0-PHASE-2-regime-analytics-bundles-260228.md` | P0 | Regime labels, episodes, transition matrices bundle | PRDM1 (8/8 done) | **Complete** |
| `PRD-P0-PHASE-2-ruin-simulator-bundles-260228.md` | P0 | Risk-of-ruin curves, scenario comparisons, sizing bands bundle | PRDM1 (6/6 done) | **Complete** |
| `PRD-P0-PHASE-2-convexity-validation-bundles-260228.md` | P0 | Gamma proxy, skew, tail metrics, crisis alpha bundle | PRDM1 (5/5 done) | **Complete** |
| `PRD-P0-PHASE-2-feature-importance-bundles-260228.md` | P0 | Top-k features, stability, per-regime importance bundle | PRDM1 (7/7 done) | **Complete** |
| `PRD-P0-PHASE-2-volatility-transition-forecast-bundles-260228.md` | P0 | Vol transition model, calibration, predictions bundle | PRDM1 (6/6 done) | **Complete** |
| `PRD-P0-PHASE-2-cross-venue-eval-bundles-260228.md` | P0 | Cross-venue overlay economics, staleness sensitivity bundle | PRDM1 (7/7 done) | **Complete** |
| `PRD-P0-PHASE-2-strategy-inference-260302.md` | P0 | Master PRD: infer decision rules from account trades; hypothesis engine, rule induction, backtesting, artifact builder | PRDM1 (10/10), PRDM2 (8/8), PRDM3 (6/6) | **Complete** |
| `PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md` | P1 | Fair probability modeling, edge estimation, leader classification, config recommendations | PRDM1 (9/9), PRDM2 (6/6), PRDM3 (5/5) | **Complete** |

---

## Milestone files

| PRDM# | PRD | Tasks | Status |
|--------|-----|-------|--------|
| `PRDM1-P0-PHASE-2-artifact-registry-and-report-bundles-260302.md` | Artifact registry | 8 | **Complete** (25 tests, all pass) |
| `PRDM1-P0-PHASE-2-regime-analytics-bundles-260302.md` | Regime analytics | 8 | **Complete** (14 tests, all pass) |
| `PRDM1-P0-PHASE-2-feature-importance-bundles-260302.md` | Feature importance | 7 | **Complete** (13 tests, all pass) |
| `PRDM1-P0-PHASE-2-ruin-simulator-bundles-260302.md` | Ruin simulator | 6 | **Complete** (16 tests, all pass) |
| `PRDM1-P0-PHASE-2-convexity-validation-bundles-260302.md` | Convexity validation | 5 | **Complete** (13 tests, all pass) |
| `PRDM1-P0-PHASE-2-volatility-transition-forecast-bundles-260302.md` | Vol transition forecast | 6 | **Complete** (6 tests, all pass) |
| `PRDM1-P0-PHASE-2-cross-venue-eval-bundles-260302.md` | Cross-venue eval | 7 | **Complete** (8 tests, all pass) |
| `PRDM1-P0-PHASE-2-strategy-inference-260302.md` | Strategy inference (foundation) | 10 | **Complete** (24 tests, all pass) |
| `PRDM2-P0-PHASE-2-strategy-inference-260302.md` | Strategy inference (rules + validation) | 8 | **Complete** (19 tests, all pass) |
| `PRDM3-P0-PHASE-2-strategy-inference-260302.md` | Strategy inference (artifact builder) | 6 | **Complete** (10 tests, all pass) |
| `PRDM1-P1-PHASE-2-polymarket-probability-modeling-260302.md` | Polymarket fair value + edge | 9 | **Complete** (21 tests, all pass) |
| `PRDM2-P1-PHASE-2-polymarket-probability-modeling-260302.md` | Polymarket leader classification + temporal-arb | 6 | **Complete** (19 tests, all pass) |
| `PRDM3-P1-PHASE-2-polymarket-probability-modeling-260302.md` | Polymarket config recommendations + leader quality | 5 | **Complete** (13 tests, all pass) |

---

## Dependency graph (suggested order)

1. **Artifact registry** (P0) — defines the bundle schema all other PRDs depend on
2. **Regime analytics** (P0) — regime labels feed into feature importance, vol-transition, and strategy inference
3. **Feature importance** (P0) — informs feature selection for downstream models
4. **Ruin simulator** (P0) — risk framework needed before deploying strategies
5. **Convexity validation** (P0) — validates engine used by strategies
6. **Volatility transition forecast** (P0) — feeds regime-aware models
7. **Cross-venue eval** (P0) — overlay economics for multi-venue deployment
8. **Strategy inference** (P0 master) — pulls together all bundle types
9. **Polymarket probability modeling** (P1) — builds on strategy inference foundation

---

## Current blockers

- None — all Phase 2 PRDs (P0 and P1) are complete.

---

## Next actions

- All 9 active PRDs are complete across 14 milestones.
- Phase 2 deliverables: 11 bundle types, 295 tests, 0 regressions.
- Next: P2 stretch items (multi-leader portfolio, cross-platform, ML meta-models) when prioritized.
