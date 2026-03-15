# PRDM3 — Strategy Inference: Deployable Artifact Builder

**PRD:** `PRD-P0-PHASE-2-strategy-inference-260302.md`
**Status:** Complete
**Last updated:** 2026-03-02

> PRDM3 covers the **artifact builder** that converts validated strategy candidates into deployable specifications for Crank consumption.

---

## Tasks

- [x] T1: `StrategySpec` dataclass — rules, feature contract, thresholds, sizing, risk limits, provenance, validation summary
- [x] T2: `build_strategy_spec()` — convert candidates + validation results into deployable spec; filter by confidence, deduplicate, sort by lift
- [x] T3: `build_strategy_artifact_bundle()` — full pipeline: load → features → hypotheses → rules → validation → spec → bundle
- [x] T4: `BundleType.STRATEGY_ARTIFACT` registration + validator rules (strategy_spec.json required)
- [x] T5: CLI `run-strategy-artifact` subcommand
- [x] T6: Tests — 10 tests covering spec, report, bundle files, validation, JSON structure

---

## Checklist

- [x] dataset contract changes: N/A
- [x] feature contract changes: strategy_spec.json defines feature_contract for Crank consumption
- [x] export + ingestion validation: `validate_bundle()` passes for strategy_artifact type
- [x] parity test pass/fail: 10 tests, all pass (242 total, 0 regressions)

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/inference/artifact.py` | StrategySpec, build_strategy_spec, artifact report, artifact bundle builder |
| `tests/test_strategy_artifact.py` | 10 tests |
| `src/mentat/cli.py` | `run-strategy-artifact` subcommand |

---

## Bundle contents

| File | Format | Description |
|------|--------|-------------|
| `bundle.json` | JSON | Standard bundle metadata |
| `report.md` | Markdown | Strategy overview, rules, thresholds, sizing, risk limits, validation |
| `strategy_spec.json` | JSON | Deployable spec: rules, feature_contract, thresholds, sizing, risk_limits, validation, provenance |
| `account_stats.json` | JSON | Account trade statistics |
| `hypothesis_results.json` | JSON | Hypothesis suite results |
| `validation.json` | JSON | Walk-forward, placebo, latency sensitivity |

---

## strategy_spec.json schema

```json
{
  "name": "...",
  "version": "1.0.0",
  "rules": [{"condition": "...", "confidence": 0.8, "lift": 1.5}],
  "rule_logic": "any",
  "feature_contract": {"feature_names": ["..."]},
  "thresholds": {"entry_confidence": 0.6, "exit_confidence": 0.4},
  "sizing": {"position_size_mode": "fixed_fraction", "position_fraction": 0.05, "max_position_fraction": 0.20},
  "risk_limits": {"max_daily_loss_pct": 5.0, "max_drawdown_pct": 15.0, "max_concurrent_positions": 3},
  "validation": {"oos_sharpe": ..., "oos_accuracy": ..., "placebo_significant": true/false, "latency_sensitivity": "..."},
  "provenance": {"dataset_hash": "...", "inference_bundle_path": null}
}
```
