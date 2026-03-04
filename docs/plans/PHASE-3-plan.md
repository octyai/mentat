# Phase 3 Plan: Live Intelligence & Multi-Leader Portfolios

**Date:** 2026-03-03
**Status:** Draft — awaiting approval before PRD decomposition

---

## Context

Phase 2 is **complete** (9 PRDs, 14 milestones, 295 tests, 0 regressions). It delivered:

- **Strategy inference engine** — hypothesis testing, rule induction, walk-forward validation, deployable strategy artifacts
- **Polymarket probability modeling** — fair value, edge estimation, 4-family leader classification, quality scoring, config recommendations
- **Bundle infrastructure** — 11 bundle types, universal schema, SHA-256 integrity, validator, API endpoints
- **Advanced backtesting** — convexity, cross-venue, Monte Carlo, ruin simulation, vol transition forecasting
- **Crank-control E2E integration** — 7 Polymarket hooks wired to leader detail + list pages

### What's missing

Phase 2 produces analysis **at rest** — you click "Analyze" and get a one-shot report. The system doesn't yet:

1. **Compose leaders into portfolios** — each leader is scored individually; no multi-leader allocation or overlap-adjusted selection
2. **React to live state** — no regime-aware strategy switching, no drift-triggered re-analysis, no performance monitoring loop
3. **Close the Crank consumption loop** — Mentat produces strategy artifacts (rules, ONNX), but Crank's strategy engine doesn't yet load them dynamically
4. **Extend beyond Polymarket** — the probability modeling is Polymarket-specific; Kalshi and other prediction markets are structurally similar but need venue adapters

---

## Proposed PRDs

### P0-1: Multi-Leader Portfolio Selection & Allocation

**Why:** Individual leader analysis is done (Phase 2), but choosing *which* leaders to copy and *how much* to allocate is still manual. This is the highest-leverage next step — it directly improves Crank's copy-trading PnL.

**Scope:**
- **Correlation matrix** across analyzed leaders (using edge timeseries, not just asset overlap)
- **Portfolio optimizer** — maximize expected edge subject to:
  - Max correlation constraint (diversification)
  - Min quality score threshold
  - Max total allocation budget
  - Strategy family balance constraints (avoid all-directional)
- **Allocation weights** output — per-leader fraction of deploy budget
- **Rebalance signal** — when new analysis arrives or leader quality degrades, emit a recommended rebalance
- **Bundle type:** `PORTFOLIO_ALLOCATION` (extends artifact schema)
- **API:** `POST /api/polymarket/portfolio/optimize`, `GET /api/polymarket/portfolio/current`

**Cross-repo:**
- `[repo: crank-control]` Portfolio allocation card on copy leaders page, allocation pie chart, rebalance button
- `[repo: crank]` Consume allocation weights in copy-trade executor sizing logic

**Estimated milestones:** 2 (M1: correlation + optimizer, M2: API + bundle + rebalance signal)

---

### P0-2: Live Drift Monitor & Re-Analysis Triggers

**Why:** Phase 2 analysis is one-shot. Leader behavior changes — regime shifts, strategy decay, edge erosion. We need automated monitoring that flags when re-analysis is needed and optionally triggers it.

**Scope:**
- **Edge decay monitor** — track realized edge vs predicted edge over rolling windows (24h, 7d, 30d)
- **Classification drift detector** — re-run classification features on latest trades, compare to last analysis; flag if primary family changed or confidence dropped below threshold
- **Quality score tracker** — persist historical quality scores per leader, compute delta and trend
- **Alert conditions:**
  - Edge survival dropped below config threshold
  - Classification family changed
  - Quality score dropped by >15 points
  - Leader went inactive (no trades for N hours)
- **Trigger modes:**
  - `alert_only` — emit alert via API (Crank-control polls)
  - `auto_reanalyze` — automatically POST /api/polymarket/analyze when trigger fires
- **Persistence:** SQLite or JSON-based state file (lightweight, no external DB dependency)
- **API:** `GET /api/polymarket/monitors`, `POST /api/polymarket/monitors/{address}/configure`, `GET /api/polymarket/alerts`

**Cross-repo:**
- `[repo: crank-control]` Alert feed on leader detail page, monitor status indicator, configure thresholds in settings
- `[repo: crank]` Operational alert integration — pause/flag leaders whose edge has decayed

**Estimated milestones:** 3 (M1: edge + classification drift detectors, M2: persistence + alert conditions, M3: auto-reanalyze + API)

---

### P0-3: Strategy Artifact Consumption in Crank

**Why:** Mentat produces `StrategySpec` artifacts (rules, rule_logic, feature_names, optional ONNX) but Crank doesn't yet load them. This closes the loop from research to execution.

**Scope (Mentat-side):**
- **Strategy artifact versioning** — version field, compatibility check (breaking vs additive)
- **Strategy registry API** — `GET /api/strategies`, `GET /api/strategies/{id}`, `POST /api/strategies/{id}/activate`
- **Feature contract bridge** — map Mentat inference features → Crank FeaturePipe features, emit mapping artifact
- **Validation endpoint** — `POST /api/strategies/{id}/validate` — dry-run against sample data, report if features are available and rules evaluate correctly
- **Bundle type:** extend `STRATEGY_ARTIFACT` with `status: draft | validated | active | retired`

**Cross-repo:**
- `[repo: crank]` Strategy loader: read StrategySpec from Mentat registry, instantiate as Crank Strategy trait impl. Config: `[ml.strategy_source] = "mentat"` or `"local"`.
- `[repo: crank]` Parity test: Mentat backtest vs Crank backtest on same strategy artifact + data
- `[repo: crank-control]` Strategy catalog page showing Mentat-published strategies, activation controls

**Estimated milestones:** 2 (M1: registry + versioning + validation, M2: feature bridge + activate/retire lifecycle)

---

### P1-1: Cross-Platform Venue Adapters (Kalshi)

**Why:** The Polymarket probability modeling is venue-specific but the core math (fair value, edge, classification) is venue-agnostic. Kalshi has similar binary/range markets with different fee structures, settlement rules, and data formats.

**Scope:**
- **Venue adapter interface** — abstract `VenueAdapter` with methods: `load_trades()`, `fetch_trades(address)`, `market_meta()`, `fee_schedule()`, `settlement_rules()`
- **Polymarket adapter** — refactor existing code to implement the interface (backward compatible)
- **Kalshi adapter** — authenticated REST API client (trade history endpoint, pagination, rate limiting), Kalshi fee schedule, Kalshi settlement rules (yes/no binary, range brackets)
- **Unified analysis pipeline** — `build_polymarket_bundle()` → `build_venue_bundle(adapter)`, same downstream (edge, classification, quality, config rec)
- **API:** Existing polymarket endpoints get a `venue` query param; new `GET /api/venues` discovery endpoint
- **Config:** `MENTAT_KALSHI_API_KEY` env var, optional `MENTAT_KALSHI_BASE_URL` override

**Cross-repo:**
- `[repo: crank-control]` Venue selector on analysis form, venue badge on leader cards
- `[repo: crank]` Venue-aware copy-trade config (fee_rate, settlement per venue)

**Estimated milestones:** 3 (M1: adapter interface + Polymarket refactor, M2: Kalshi API client + adapter, M3: unified pipeline + API + config)

---

### P2-1: ML Meta-Models for Leader Classification

**Why:** Phase 2 leader classification uses heuristic score-based rules (threshold on holding time, trade frequency, directional bias). Replacing heuristics with a trained classifier improves accuracy and enables continuous improvement from labeled data.

**Scope:**
- **Training data pipeline** — use Phase 2 heuristic classifications as weak labels, allow manual label override
- **Feature engineering** — reuse `leader_features.py` features plus new aggregate features (edge stability, regime sensitivity, temporal pattern)
- **Model training** — LightGBM multiclass (4 families + "mixed"), with calibration
- **Evaluation** — cross-validated accuracy, confusion matrix, comparison to heuristic baseline
- **ONNX export** — classification model as ONNX artifact, feature config, short doc
- **Inference integration** — `classifier.py` uses ONNX model when available, falls back to heuristic
- **Bundle type:** extend `POLYMARKET_EDGE` bundle to include classification model artifact

**Cross-repo:**
- `[repo: crank-control]` Classification confidence source indicator (heuristic vs ML), model version display

**Estimated milestones:** 2 (M1: training pipeline + evaluation, M2: ONNX export + inference integration + fallback)

---

## Priority & Sequencing

```
Phase 3a (parallel, no dependencies between them):
  P0-1  Multi-Leader Portfolio         ← highest business impact
  P0-2  Live Drift Monitor             ← highest operational impact

Phase 3b (depends on 3a):
  P0-3  Strategy Artifact Consumption  ← closes research→execution loop
  P1-1  Cross-Platform Venues          ← extends market coverage

Phase 3c (depends on sufficient labeled data from 3a/3b usage):
  P2-1  ML Meta-Models                 ← replaces heuristics with learned models
```

**Total estimated milestones:** 12 across 5 PRDs

---

## Success Criteria (Phase 3)

1. **Portfolio optimization** produces allocation weights that outperform equal-weight in backtest (measured by Sharpe delta)
2. **Drift monitor** detects simulated leader decay within 2 rolling windows and fires correct alert
3. **Strategy artifacts** round-trip: Mentat produces → Crank loads → backtest matches Mentat's backtest within parity tolerance
4. **Kalshi adapter** processes real Kalshi trade export and produces valid edge bundle
5. **ML classifier** achieves >80% accuracy on 4-family classification (cross-validated), with graceful heuristic fallback

---

## Non-Goals (Phase 3)

- Real-time streaming analysis (batch/request-response is sufficient for now)
- Multi-model ensemble strategies (single best model per leader/venue)
- Automated capital deployment (humans approve allocation changes)
- External data sources beyond trade logs (news, social, on-chain beyond trades)
- Decentralized identity or on-chain verification of leader provenance

---

## Decisions (resolved)

1. **Portfolio optimizer algorithm** — **Shrinkage mean-variance** (Ledoit-Wolf on covariance). Uses Phase 2 mean_edge estimates. Falls back to equal-weight when data is thin (<5 leaders or <30d history).
2. **Drift monitor persistence** — **SQLite** (stdlib `sqlite3`). Handles concurrent reads, supports "last N scores for leader X" and "alerts since timestamp T" queries natively. No external DB process.
3. **Kalshi data access** — **API client** (authenticated REST). Kalshi has not been implemented side-by-side with Polymarket yet, so the venue adapter + Kalshi API client are a single deliverable. Scope: trade history endpoint, fee schedule, rate limiting, pagination.
4. **ML meta-model labeling** — **Semi-supervised**. Use heuristic labels as starting dataset, surface lowest-confidence classifications for manual review/correction, then train. Depends on enough leaders analyzed through Phase 3a usage before training is viable.
