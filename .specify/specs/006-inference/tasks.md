# Tasks: 006-inference

## Review Backfilled Spec

- [ ] **TASK-006-001**: Review 12 user stories for accuracy — confirm all reflect intended behavior, not just current implementation. Pay special attention to the AttackVector protocol, Bonferroni correction, and StrategySpec contract with Crank.
- [ ] **TASK-006-002**: Verify `DirectionalSignalCoupling` price proxy — it uses the last 20% of trades as price movement proxy. Confirm whether this is intentional or a placeholder for real price data integration.
- [ ] **TASK-006-003**: Confirm `walk_forward_validate()` hardcoded DecisionTree is intentional — backtest module's `walk_forward.py` supports multiple estimators. Determine if inference should match.
- [ ] **TASK-006-004**: Review whether composite candidate edge averaging is statistically sound — averaging expected edges of potentially overlapping rules may not be meaningful.
- [ ] **TASK-006-005**: Confirm the promote API does not auto-register in StrategyRegistry — verify whether this is intentional (requires explicit scan) or a gap.
- [ ] **TASK-006-006**: Mark spec status as "Draft" or "Approved" after review.

## Identified Gaps (from backfill analysis)

- [ ] **TASK-006-010**: **Missing test coverage for validation.py** — `walk_forward_validate()`, `placebo_test()`, and `latency_sensitivity()` are tested in `test_strategy_inference_prdm2.py` but only with happy-path and insufficient-data cases. No tests for: fold structure correctness (expanding window), OOS Sharpe computation, max drawdown formula, placebo p-value calibration under null, latency decay curve shape. Priority: P1 (these are the quality gates for strategy promotion).
- [ ] **TASK-006-011**: **Missing test coverage for rules.py edge cases** — `extract_tree_rules()` tree-walking is tested indirectly, but no tests for: deeply nested trees (max_depth=4 produces up to 16 leaf nodes), trees with missing features, single-class trees, rules with very low support. Priority: P1 (rules are the core inference output).
- [ ] **TASK-006-012**: **Missing test coverage for artifact.py** — `StrategySpec` construction and `build_strategy_artifact_bundle()` are tested in PRDM2 tests, but no tests for: `StrategyStatus` transitions (VALID_TRANSITIONS enforcement), `build_strategy_spec()` with missing fields, artifact report section completeness, feature contract validation. Priority: P1 (StrategySpec is the Crank deployment contract).
- [ ] **TASK-006-013**: **Missing test coverage for feature_mapping.py** — no dedicated tests. `build_feature_mapping()` and `validate_feature_mapping()` are exercised indirectly via artifact tests. No tests for: non-contiguous indices, mismatched feature_names/indices keys, empty feature list, normalization params roundtrip. Priority: P1 (FeatureMapping is part of the Crank contract).
- [ ] **TASK-006-014**: **Missing test coverage for dry_run.py** — no dedicated tests. `validate_strategy()` is not directly tested. No coverage for: missing strategy_spec.json, missing feature_mapping.json, incomplete spec sections, invalid status value, feature mapping inconsistency. Priority: P1 (dry-run is the validation gate before deployment).
- [ ] **TASK-006-015**: **Missing test coverage for ab_registry.py** — no dedicated tests. ABTestRegistry save/get/list/delete/scan are untested. Priority: P2.
- [ ] **TASK-006-016**: **Missing test coverage for registry.py** — no dedicated tests. StrategyRegistry scan/list/get/update_status/set_ab_role/list_by_role are untested. The VALID_TRANSITIONS enforcement via `update_status()` has no dedicated test. Priority: P1 (status transitions are a safety gate).
- [ ] **TASK-006-017**: **Missing test for hypothesis Bonferroni calibration** — the suite applies Bonferroni correction, but no test verifies that the adjusted alpha is correct (alpha/n_tests) or that false-positive rates are controlled. Priority: P1 (Bonferroni is the core statistical safety mechanism).
- [ ] **TASK-006-018**: **No Prometheus metrics** — the inference module has no Prometheus counters for: pipeline run count, pipeline duration, hypothesis pass/fail rate, promotion count, validation failure count. Priority: P3.
- [ ] **TASK-006-019**: **No concurrency safety in registries** — both ABTestRegistry and StrategyRegistry use file-based JSON with in-memory cache and no locking. Concurrent operations could corrupt files or serve stale data. Priority: P3 (currently single-process usage).
- [ ] **TASK-006-020**: **`__init__.py` has no re-exports** — unlike other modules (export, backtest), `inference/__init__.py` is just a docstring. Public API is not discoverable via `from mentat.inference import ...`. Priority: P2.

## Cross-Spec Dependencies

- [ ] **TASK-006-021**: Validate StrategySpec contract with Crank — confirm `strategy_spec.json` schema (rules, feature_contract, thresholds, sizing, risk_limits) matches Crank's strategy loader. Cross-reference with Crank repo.
- [ ] **TASK-006-022**: Validate FeatureMapping contract with Crank — confirm `feature_mapping.json` schema (feature_names, feature_indices, normalization) matches Crank's feature vector construction. Cross-reference with Crank repo.
- [ ] **TASK-006-023**: Ensure STRATEGY_INFERENCE and STRATEGY_ARTIFACT bundle types have correct REQUIRED_FILES entries in `export/artifact_schema.py` (Spec 005 dependency). Cross-reference TASK-005-021.
- [ ] **TASK-006-024**: Verify discovery→inference link — `polymarket/discovery.py` references inference results. Confirm the link mechanism (bundle name? leader address?) is stable and documented.
