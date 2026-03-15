# PRD (P1) — Polymarket Probability Modeling + Leader Reverse-Engineering (Mentat)

**Doc ID:** M-PRD-POLYPROB-001
**Priority:** P1
**Phase scope:** Phase 2
**Status:** Complete
**Owner:** Mentat
**Component:** `mentat` (research / backtest / validation / model training)
**Feeds:** polymarket-crawler (leader trades), crank (execution events), external spot price data (BTC/ETH)
**Last updated:** 2026-03-02

> **Notation:** This PRD is **post-MVP** for the overall product. Items labeled **[P1-V1]** are the first deliverable set for Mentat Phase 2. Stretch items are labeled **P2**.

---

## 1. Problem statement
MVP is copy-only. Phase 2 needs to answer:
1) **Is the leader making EV-positive trades, or just latency capture?**
2) **What strategy class does the leader resemble?** (directional, breakout, mean reversion, barrier, etc.)
3) **Can we trade profitably without copying** by modeling fair probabilities and identifying mispricings?

Mentat is the research system for:
- probability/fair-value modeling,
- backtesting/validation,
- leader behavior inference,
- producing deployable strategy artifacts (later) and configuration recommendations.

---

## 2. Goals
### 2.1 V1 (Phase 2) goals
1. **[P1-V1] Implied probability extraction** for Polymarket contracts.
2. **[P1-V1] Fair probability model** for BTC/ETH strike markets (e.g., “BTC above X at time T”).
3. **[P1-V1] Edge estimator**: `edge = P_fair - P_market` adjusted for fees/spread.
4. **[P1-V1] Trade filters** that predict when copying is likely adverse-selected.
5. **[P1-V1] Leader classification** into A–D strategy families:
   - A directional
   - B breakout
   - C mean reversion
   - D barrier/range
6. **[P1-V1]** Generate **parameter recommendations** (drift, min liquidity, throttle, deploy budget) based on backtest.

### 2.2 Stretch (later)
- **P2** Multi-leader portfolio selection and dynamic allocation.
- **P2** Cross-platform market comparison (Kalshi, others).
- **P2** ML-based meta-models for leader inference.

---

## 2.3 Roadmap summary
- **P1-V1:** analytic baseline probability model + edge accounting + leader inference + config recommendations.
- **P2:** ML upgrades, multi-leader portfolio allocation, cross-platform comparisons.

---

## 3. Non-goals
- Any market manipulation.
- Building the production copy engine (Crank responsibility).
- Real-time trading decisions directly from Mentat in Phase 2 (Mentat produces models/config, Crank executes).

---

## 4. Data requirements
### 4.1 Polymarket market data
- Market metadata: strike, expiry, settlement rule, tick size.
- Order book snapshots (L1/L2) and trades.
- Historical price series (YES/NO price over time).

### 4.2 Leader data
- Timestamped leader fills/trades with market identifiers.
- Observed latency between leader trade and our observation (from crawler logs).

### 4.3 Spot reference data
- BTC/ETH spot index (high-frequency if possible).
- Volatility estimates (realized vol windows).

### 4.4 Execution data (optional)
- Crank events for our fills and realized PnL.

---

## 5. Modeling approach (Phase 2 baseline)
### 5.1 Implied probability
- Approximate: `P_implied ≈ price_yes` (after accounting for spread/fees depending on trade direction).
- Track best bid/ask to compute actionable implied probabilities.

### 5.2 Fair probability (baseline analytic)
For “BTC above X at T” markets:
- Model log returns over horizon `τ` with volatility `σ(τ)`.
- Compute probability `P(S_T > X)` using a lognormal approximation.
- Use realized volatility or a blended estimator.

### 5.3 Fee/spread adjustment
Compute a conservative tradable edge:
- Use best ask for buys, best bid for sells.
- Subtract taker fees when crossing.

### 5.4 Edge-aware execution constraints
Mentat outputs recommended constraints:
- max drift threshold vs expected edge
- min liquidity threshold
- max spread threshold

---

## 6. Leader reverse-engineering (inference)
### 6.1 Feature extraction
Per leader trade:
- time-to-expiry
- distance to strike (`moneyness`)
- market implied probability at trade time
- spot momentum indicators (returns over 1m/5m/15m/1h)
- volatility regime (RV percentile)
- mean-reversion indicators (z-score vs moving average)
- whether leader is net adding vs trimming

### 6.2 Classification heuristics (first pass)
- Directional: trades cluster around momentum direction, holds longer.
- Breakout: entries correlate with level breaks and short latency.
- Mean reversion: entries after sharp moves; exits quickly on reversion.
- Barrier: trades tied to strike proximity and time decay.

### 6.3 Temporal-arb quantification
- “copy survivability” curve as function of imposed latency and drift.
- Estimate how much of leader PnL disappears as latency increases.

Outputs:
- leader tags + confidence
- recommendation: copy vs don’t copy

---

## 7. Outputs to production
Mentat produces artifacts:
1. **Config recommendations** for crank-control:
   - drift tiers
   - min liquidity
   - max spread
   - throttle targets
   - daily deploy budget
2. **Leader quality score** (fillability-adjusted)
3. (Later) Strategy model artifacts for Crank (e.g., ONNX) — not in Phase 2 MVP.

---

## 8. Validation / evaluation
- Backtest replay on historical Polymarket markets.
- Compare:
  - leader realized outcomes vs fair probability
  - copy survivability vs latency
  - our “model trades” vs baseline copy
- KPIs:
  - expected value per trade after costs
  - drawdown under conservative assumptions
  - robustness across market regimes

---

## 9. Implementation plan (high level)
1. Data ingestion pipelines (Polymarket + spot index)
2. Normalized dataset schema (Parquet)
3. Baseline probability model
4. Leader classification + temporal-arb scoring
5. Report generator for crank-control UI

---

## 10. Open items
- Precise settlement/oracle rules for each market type must be encoded to avoid modeling errors.
- Determine best spot index source and timestamp alignment.
