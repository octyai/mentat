# PRDM2 — Polymarket Probability Modeling: Leader Classification + Temporal-Arb Scoring

**PRD:** `PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md`
**Status:** Complete
**Last updated:** 2026-03-02

> PRDM2 covers **leader strategy classification** into A–D families (directional, breakout, mean reversion, barrier) and **temporal-arb scoring** (copy survivability as function of latency).

---

## Tasks

- [x] T1: `leader_features.py` — extract per-leader features: holding_time distribution, momentum alignment, strike proximity, volatility regime preference, edge profile
- [x] T2: `classifier.py` — `ClassificationResult` dataclass + `classify_leader(features)` heuristic classifier → A/B/C/D tags with confidence
- [x] T3: `temporal_arb.py` — `copy_survivability_curve(trades_df, delays)` → EV decay at each latency step; `temporal_arb_score(curve)` → score + classification (latency_arb / copyable / robust)
- [x] T4: Report generation — leader classification + temporal-arb sections added to `generate_edge_report()`
- [x] T5: Extended `build_polymarket_bundle()` to include leader_classification.json + temporal_arb.json
- [x] T6: Tests — 19 tests covering features, classification, temporal-arb, extended bundle

---

## Checklist

- [x] dataset contract changes: N/A
- [x] feature contract changes: leader-level features (holding_time_med, momentum_corr, strike_proximity, vol_preference, edge_profile)
- [x] export + ingestion validation: bundle includes leader_classification.json and temporal_arb.json
- [x] parity test pass/fail: 282 tests pass, 0 regressions

---

## Strategy family definitions

| Family | Label | Signals |
|--------|-------|---------|
| Directional | A | Trades cluster with momentum; longer holds; positive correlation with trend |
| Breakout | B | Entries at level breaks; short latency; high correlation with volatility expansion |
| Mean Reversion | C | Entries after sharp moves; quick exits on reversion; negative momentum correlation |
| Barrier/Range | D | Trades tied to strike proximity; time-decay exploitation; sensitivity to TTE |

## Temporal-arb scoring

Copy survivability curve: EV at each latency step (0, 1, 2, ... max_delay).
- **Latency arb**: EV collapses > 50% by step 2
- **Copyable**: EV remains > 50% through step 5
- **Robust**: EV remains > 80% through step 10
