# PRDM2 — Strategy Inference: Rule Induction, Candidate Generation & Walk-Forward Validation

**PRD:** `PRD-P0-PHASE-2-strategy-inference-260302.md`
**Status:** Complete
**Last updated:** 2026-03-02

> PRDM2 covers **rule induction** from trade features, **candidate strategy generation**, and **walk-forward out-of-sample validation** with placebo tests.

---

## Tasks

- [x] T1: `extract_tree_rules()` / `extract_rules_from_trades()` — fit DecisionTree on trade features → extract human-readable IF/THEN rules with support, confidence, lift
- [x] T2: `StrategyCandidate` dataclass — rules, feature contract, description, validation metrics, hypothesis support
- [x] T3: `generate_candidates()` — produce ranked candidates from rules + hypothesis evidence; single-rule + composite strategies
- [x] T4: `walk_forward_validate()` — expanding-window OOS validation with per-fold and aggregate metrics (accuracy, Sharpe, PnL, drawdown)
- [x] T5: `placebo_test()` — shuffled-label null distribution with empirical p-value
- [x] T6: `latency_sensitivity()` — delayed signal execution with EV decay curve and sensitivity classification
- [x] T7: Extended `build_strategy_inference_bundle()` — includes rules.json, candidates.json, validation.json; excludes leaky features (pnl_pct)
- [x] T8: Tests — 19 tests covering rule extraction, candidates, walk-forward, placebo, latency, extended bundle

---

## Checklist

- [x] dataset contract changes: N/A
- [x] feature contract changes: Leaky feature exclusion (pnl_pct) for rule extraction and validation
- [x] training + evaluation outputs: walk-forward OOS metrics, placebo p-value, latency decay curve
- [x] export + ingestion validation: extended bundle validates with rules, candidates, validation artifacts
- [x] parity test pass/fail: 19 tests, all pass (232 total, 0 regressions)

---

## Dependencies

- PRDM1 (schema, features, hypothesis engine) — Complete

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/inference/rules.py` | ExtractedRule, StrategyCandidate, tree rule extraction, candidate generation |
| `src/mentat/inference/validation.py` | Walk-forward validation, placebo test, latency sensitivity |
| `src/mentat/inference/bundle.py` | Extended bundle builder with PRDM2 outputs |
| `tests/test_strategy_inference_prdm2.py` | 19 tests |

---

## Extended bundle contents

| File | Format | Description |
|------|--------|-------------|
| `rules.json` | JSON | Extracted rules with metadata (n_rules, accuracy, features_used) |
| `candidates.json` | JSON | Ranked strategy candidates with hypothesis support |
| `validation.json` | JSON | walk_forward (per-fold + OOS), placebo (null dist), latency_sensitivity (decay curve) |

---

## Key design decisions

- **Leaky feature exclusion**: `pnl_pct` is derived from `realized_pnl` (the prediction target) and is automatically excluded from rule extraction and validation to prevent data leakage.
- **`n_node_samples`** used for support counting instead of normalized `tree_.value` to get actual sample counts.
- **Bonferroni-corrected** placebo: empirical p-value from shuffled labels.
- **Latency classification**: high (>50% decay at 2 steps), moderate (20-50%), low (<20%).
