# PRD — Strategy Inference from Account Orders (Polymarket-first)

**Doc ID:** M-PRD-STRATINFER-001
**Priority:** P0
**Phase scope:** Phase 2 (anchor); spans P0–P2
**Status:** Draft
**Owner:** Mentat
**Platforms:** Crank (execution), Crank Control (control-plane UI), Mentat (research/backtest/ML)
**Last updated:** 2026-03-02

**Scope:** Infer the underlying *decision rule(s)* behind an account’s trades so we can transition from copy-trading to **direct strategy execution**.

> **Important:** This PRD is explicitly *not* about manipulating markets or inducing outcomes. It is about inference, modeling, and executing legitimate strategies.

---

## Context

MVP is copy-trading Polymarket accounts. Post-MVP, we want to:
1) identify repeatable decision logic behind high-performing accounts,  
2) validate it out-of-sample,  
3) convert it into a deployable strategy artifact for Crank.

Example raw closed-position data includes fields like `avg_price`, `condition_id`, `cur_price`, `outcome`, `outcome_index`, `proxy_wallet`, `realized_pnl`, `slug`, `timestamp`, `title`, `total_bought`. fileciteturn1file0

---

## Definitions

- **Leader / Target account:** the wallet/profile being analyzed.
- **Trade event:** a buy/sell (or net position change) in a specific market/condition.
- **Market / Condition:** Polymarket condition id + slug + metadata.
- **Inference:** mapping observed behavior to a set of candidate hypotheses and/or a learned policy.
- **Strategy artifact:** a versioned spec or executable package (rules, parameters, optionally ONNX) that can be executed by Crank.
- **Attack vector:** a concrete analytic approach to infer a strategy class, parameterization, and operational constraints.

---

## Key Outputs (end-to-end)

1) **Account Behavior Report** (Mentat): strategy hypotheses + evidence + stats + failure modes.
2) **Strategy Candidate(s)** (Mentat): backtested, risk-scoped, versioned.
3) **Strategy Artifact** (Mentat → Crank): executable spec + config + feature contract.
4) **Deployment & Monitoring** (Crank + Crank Control): promote to shadow/live, watch performance drift, rollback.

---

## Non-Goals (for this PRD)

- Social engineering, credential theft, or account compromise.
- Market manipulation, coercive coordination, or prohibited conduct.
- Guaranteed profitability (we will implement robust validation to reduce overfitting).

---

## Constraints & Principles

- **Robust to latency and adverse selection:** inference must account for the fact that the leader may have lower latency.
- **Statistical rigor:** multiple-hypothesis correction, walk-forward validation, leakage controls.
- **Explainability by default:** we should be able to explain “why we think this is a breakout policy” before we ship it.
- **Composable:** allow mixtures of strategies (e.g., time-of-day + volatility filter + directional classifier).


# PRD Scope: Mentat (Research / Backtest / Inference)

## Goal (Mentat)
Build the inference pipeline that turns **account trade logs** into:
- a ranked set of strategy hypotheses,
- validated strategy candidates,
- deployable artifacts for Crank.

## Input Data (Polymarket-first)
We will ingest:
- Closed positions / realized outcomes (example schema: `avg_price`, `realized_pnl`, `total_bought`, `timestamp`, `slug`, etc.). fileciteturn1file0
- Trade-level data if available (preferred): fills, partial fills, cancels.
- Market metadata: condition_id, expiry window, tick size, fee schedule, liquidity.
- Underlying spot data: BTC/ETH OHLCV, returns, realized volatility, regimes.

## Architecture (P0)
### 1) Data Contract & Normalization
- Normalize all events to a canonical schema:
  - `event_ts_ms`, `market_id`, `instrument`, `side`, `price`, `size`, `t_end_ms`, `tle_ms`, `fees`, `spread`, `depth`
- Build derived fields:
  - time-to-expiry, entry bucket, session bucket, volatility bucket, regime id.

### 2) Feature Engineering Library
- Time features: TOD, DOW, session, Δt, Hawkes intensity.
- Market features: spread, tick, depth proxy, liquidity proxy.
- Spot features: returns at multiple horizons, RSI/ADX/Hurst, RV pctl, BB width.
- Regime features (reuse / align with existing regime taxonomy where possible). fileciteturn3file3

### 3) Hypothesis Engine (Attack Vector Runner)
For each target account:
- Execute the attack vector suite (below) and produce:
  - tests, p-values, effect sizes,
  - fitted parameters,
  - cross-validated scores,
  - a “hypothesis likelihood” score.

### 4) Candidate Strategy Generator
- Rule induction:
  - decision trees / rule lists → human readable policy.
- Statistical models:
  - logistic/probit for direction choice.
- Mixture models:
  - HMM/mode switching.
- (Phase 2) Probability modeling:
  - implied prob vs fair prob; reservation price surfaces.

### 5) Backtesting & Validation
Mandatory:
- walk-forward OOS
- multiple hypothesis correction
- placebo tests
- latency simulation (delay sensitivity curves)
- fees/spread sensitivity
- robustness to market subset changes

### 6) Artifact Builder
Outputs:
- `strategy_spec.json` (rules/params + feature contract)
- optional `model.onnx`
- `README.md` (human explanation + risk profile)
- versioned bundle with hash + provenance:
  - dataset id, code hash, config, train/test splits.


## Comprehensive Attack Vectors (Inference Methods)

This is the core inventory. Each vector should produce:
- **Feature set**
- **Test(s) / model(s)**
- **Outputs** (hypothesis likelihood, parameter estimates)
- **Failure modes / confounders**
- **Minimum data requirement** (events count / time span)

### A. Trade-Timing Structure (calendar-time)
1. **Time-of-day clustering**
   - Detect session edges (Asia/EU/US), local maxima in activity, weekday/weekend effects.
   - Methods: circular KDE, mixture models, entropy / KL divergence vs uniform.
2. **Inter-trade interval (Δt) signatures**
   - Fixed cadence, Poisson vs Hawkes/self-exciting behavior, “bursty” execution.
   - Methods: ACF of Δt, hazard models, Hawkes fit, dispersion index.
3. **Expiry-relative timing (time-to-expiry, TTE)**
   - Particularly relevant for “Up/Down 15m” style markets.
   - Methods: regression of entry time vs TTE; clustering by (TTE bucket, direction).
4. **Event-time anchoring**
   - Trades around scheduled macro events, funding resets, liquidations.
   - Methods: event study windows; compare to randomized timestamps.

### B. Market Selection & Instrument Preference
5. **Instrument family preference**
   - BTC vs ETH; “Up/Down 15m” vs threshold markets; specific slugs repeated.
6. **Liquidity/Spread gating**
   - Does the account only trade when spread <= X or depth >= Y?
   - Methods: join with order book snapshots; logistic regression on trade occurrence.
7. **Market-maker vs directional behavior**
   - Frequent small wins suggests maker/arb; large directional positions suggests forecast.
   - Methods: holding time distribution, PnL skew, entry price proximity to mid.

### C. Directional Signal Hypotheses (spot-linked)
8. **Candle pattern coupling**
   - Do entries align with specific candle shapes (engulfing, wicks, breaks)?
   - Methods: pattern detectors; conditional hit-rate by pattern class.
9. **Trend/momentum filters**
   - MA slope, ADX, Hurst, breakout conditions.
   - Methods: regime labeling + conditional trade frequency and win rate.
10. **Mean reversion filters**
    - Z-score, BB bands, RSI divergence; reversion after spikes.
11. **Volatility state gating**
    - RV percentile, ATR regime; only trade during expansion/compression.
12. **Microstructure coupling (if data available)**
    - Order book imbalance, OFI; entry when imbalance flips.

### D. Price/Probability Modeling (prediction-market-native)
13. **Implied probability vs “fair” probability**
    - Infer if the account buys when price < f(features) and sells when price > g(features).
    - Methods: fit “reservation price” surface using observed entries/exits.
14. **Threshold/arbitrage edge**
    - For short-horizon markets, detect if they exploit lag between spot moves and market repricing.
    - Methods: align trade timestamp to spot return over next 1–10s; measure edge survival under delay.
15. **Positioning near extremes**
    - Buying YES near 0.05/0.95 indicates tail betting; near 0.5 indicates uncertain.
    - Methods: entry-price distribution; conditional returns by entry-price bucket.

### E. Execution Style & Latency Sensitivity
16. **Chase vs passive**
    - Do they cross spread immediately or place limits and wait?
    - Methods: compare entry price to contemporaneous best bid/ask; estimate aggressiveness.
17. **Slippage/latency robustness**
    - Simulate delayed copy fills; if EV collapses, likely latency arb.
    - Methods: shadow replay with delay distribution; EV vs delay curve.
18. **Order slicing / scale-in / scale-out**
    - Multiple fills in same market; pyramiding; averaging down/up.
    - Methods: cluster trades by condition_id; detect sequential adds and partial exits.

### F. Risk Management & Portfolio Construction
19. **Sizing model inference**
    - Fixed dollar, fixed % equity, Kelly-like, volatility-scaled, martingale-like.
    - Methods: regression of size vs equity, vs signal strength, vs price distance.
20. **Stop/exit logic inference**
    - Time-stop vs price-target vs probability-threshold exit.
    - Methods: survival analysis; hazard models for exit vs time and PnL.
21. **Exposure caps and max concurrent positions**
    - Detect max open count; max per-market size; correlation constraints.
22. **Drawdown response**
    - Do they reduce size after losses? cooldown periods?
    - Methods: stateful models: size_t ~ f(drawdown_t, recent pnl).

### G. Multi-Strategy Mixtures (meta-policy)
23. **Mixture-of-experts**
    - Different behaviors in different regimes/time windows.
    - Methods: HMM over latent “mode”; cluster episodes by feature state.
24. **Rule induction / program synthesis**
    - Induce human-interpretable rules that approximate trade decisions.
    - Methods: decision trees, RuleFit, Bayesian rule lists.

### H. Statistical Validation & Anti-Overfit Controls (mandatory)
25. **Walk-forward / rolling OOS**
26. **Multiple hypothesis correction**
27. **Placebo tests**
    - shuffled timestamps, shuffled directions, shuffled markets.
28. **Sensitivity to fees/spread**
29. **Latency-aware backtests**
30. **Stationarity checks**
    - performance drift; Chow tests / change-point detection.

### I. Conversion to Deployable Strategy Artifacts
31. **Specification extraction**
    - Convert inferred policy to a param set + feature contract.
32. **Code generation**
    - Rule-based strategy → Rust strategy module template.
33. **Model packaging**
    - Learned policy → ONNX + feature pipeline definition (Mentat produces; Crank consumes).


## Priorities

### MVP dependency (already)
- Copy-trade pipelines exist and provide data ingestion.

### P0 (post-MVP)
- Full hypothesis engine + rule induction + backtest suite + artifact builder (rule-based first).

### P1
- Probability modeling (fair probability surface)
- Model-based policies (ONNX) + feature importance dashboards
- Automated “temporal arb likelihood” classifier for leaders

### P2
- Program synthesis / neural policy distillation
- Cross-venue generalization (other prediction markets)

## Acceptance Criteria
- Given a target account dataset, Mentat produces:
  - a ranked hypothesis list with evidence,
  - at least one candidate policy that passes walk-forward validation,
  - a deployable artifact bundle,
  - and a reproducible run record.

