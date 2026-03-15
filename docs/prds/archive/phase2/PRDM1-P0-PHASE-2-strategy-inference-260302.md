# PRDM1 — Strategy Inference: Data Contract, Feature Library & Hypothesis Engine Framework

**PRD:** `PRD-P0-PHASE-2-strategy-inference-260302.md`
**Status:** Complete
**Last updated:** 2026-03-02

> PRDM1 covers the **foundation layer**: canonical trade schema, feature engineering for account trades, hypothesis engine framework, and initial attack vectors (timing + market selection).

---

## Tasks

- [x] T1: Canonical trade event schema (`TradeEvent` dataclass) — normalize Polymarket closed-position data to `event_ts_ms`, `market_id`, `instrument`, `side`, `price`, `size`, `realized_pnl`, `fees`, `time_to_expiry_ms`
- [x] T2: Trade event loader — read Polymarket CSV/JSON/Parquet trade logs into canonical schema; derive fields (hour, dow, session, delta_t_ms)
- [x] T3: Trade feature library — time features (TOD circular, Δt), market features (moneyness, implied prob), spot features (returns multi-horizon, RV, z-score)
- [x] T4: Hypothesis engine framework — `HypothesisResult` dataclass, `AttackVector` protocol, `run_hypothesis_suite()` with Bonferroni correction
- [x] T5: Attack vector A1 — Time-of-day clustering (chi-squared vs uniform, peak detection)
- [x] T6: Attack vector A2 — Inter-trade interval signatures (dispersion index, CV bootstrap CI, burstiness classification)
- [x] T7: Attack vector B5 — Instrument family preference (HHI, entropy, concentration classification)
- [x] T8: Attack vector C8–C11 — Directional signal coupling (point-biserial correlation at multiple horizons, regime-conditional win rates)
- [x] T9: Tests — 24 tests covering schema, features, hypothesis engine, individual attack vectors, bundle
- [x] T10: `BundleType.STRATEGY_INFERENCE` registration + bundle validator rules + CLI `run-inference` subcommand

---

## Checklist

- [x] dataset contract changes: New `TradeEvent` canonical schema for account trade data
- [x] feature contract changes: New trade feature library (TRADE_FEATURE_NAMES + SPOT_FEATURE_NAMES)
- [x] training + evaluation outputs: hypothesis results with p-values, effect sizes, Bonferroni correction
- [x] export + ingestion validation: `validate_bundle()` passes for strategy_inference type
- [x] parity test pass/fail: 24 tests, all pass (213 total, 0 regressions)

---

## Dependencies

- Artifact registry (bundle writer, validator) — Complete
- Regime analytics (regime labels for regime gating) — Complete
- Feature importance (for later feature selection) — Complete

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/inference/__init__.py` | Package init |
| `src/mentat/inference/schema.py` | TradeEvent, normalize_polymarket_trades, load_trade_events, derive_time_fields |
| `src/mentat/inference/trade_features.py` | Time, market, spot feature computation |
| `src/mentat/inference/hypothesis.py` | HypothesisResult, AttackVector protocol, 4 attack vectors, suite runner |
| `src/mentat/inference/bundle.py` | Account stats, report generator, bundle builder |
| `tests/test_strategy_inference.py` | 24 tests |
| `src/mentat/cli.py` | `run-inference` subcommand |

---

## Bundle contents

| File | Format | Description |
|------|--------|-------------|
| `bundle.json` | JSON | Standard bundle metadata |
| `report.md` | Markdown | Account overview, feature set, hypothesis results, significant findings |
| `hypothesis_results.json` | JSON | alpha, n_vectors, n_significant, per-vector results |
| `account_stats.json` | JSON | n_trades, win_rate, total_pnl, payoff_ratio, span_days, etc. |

---

## Out of scope for PRDM1

- Rule induction / decision trees (PRDM2)
- Candidate strategy generation (PRDM2)
- Walk-forward backtesting of inferred strategies (PRDM2)
- Artifact builder for deployable strategies (PRDM3)
- Probability modeling / fair value (separate Polymarket PRD)
