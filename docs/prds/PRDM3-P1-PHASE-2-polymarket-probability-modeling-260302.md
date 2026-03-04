# PRDM3 — Polymarket Probability Modeling: Config Recommendations

**PRD:** `PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md`
**Status:** Complete
**Last updated:** 2026-03-02

> PRDM3 covers **parameter recommendations** for crank-control based on backtest analysis: drift tiers, min liquidity, max spread, throttle, deploy budget, and leader quality score.

---

## Tasks

- [x] T1: `config_recommender.py` — `ConfigRecommendation` dataclass + `recommend_config(edge_summary, classification, temporal_arb, account_stats)` → drift, min_liquidity, max_spread, throttle, daily_budget
- [x] T2: `leader_quality.py` — `LeaderQualityScore` + `compute_leader_quality(features, classification, temporal_arb, edge_summary)` → composite score 0–100
- [x] T3: Extended bundle with `config_recommendation.json` and `leader_quality.json`
- [x] T4: Report sections for config recommendations and leader quality
- [x] T5: Tests — 13 tests covering recommendations, quality score, bundle integration

---

## Checklist

- [x] dataset contract changes: N/A
- [x] feature contract changes: N/A (uses existing features)
- [x] export + ingestion validation: bundle includes config_recommendation.json + leader_quality.json
- [x] parity test pass/fail: 295 tests pass, 0 regressions

---

## Config recommendation outputs

| Parameter | Description | Derivation |
|-----------|-------------|------------|
| drift_tier | max price drift before abort | Based on mean edge magnitude |
| min_liquidity | minimum depth to trade | Based on typical trade size |
| max_spread | maximum bid-ask spread | Based on edge-to-spread ratio |
| throttle_target | max trades per interval | Based on inter-trade interval distribution |
| daily_deploy_budget | max daily capital at risk | Based on win rate, payoff ratio, drawdown risk |
| leader_quality_score | composite 0–100 | Weighted: edge, classification confidence, temporal-arb robustness, win rate |
