# Feature Specification: Polymarket Leader Analysis & Portfolio Management

**Feature Branch**: `008-polymarket`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation via `speckit.sync.backfill`

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

**Scope Note**: Discovery pipeline (`discovery.py`, `discovery_db.py`) is covered by Spec 001. Reputation engine (`reputation.py`, `reputation_db.py`) is documented here but was introduced in Phase 14. This spec covers the remaining ~25 unspecced files in the polymarket module.

## User Scenarios & Testing

### User Story 1 — Compute Fair Probability for Market Outcomes (Priority: P0)

As a researcher, I want to compute fair probabilities using a lognormal model so that I can compare market prices to theoretical values and identify edge.

**Acceptance Scenarios**:

1. **Given** a market with strike, expiry, spot prices, and realized vol, **When** `compute_fair_probabilities()` runs, **Then** it adds `fair_prob`, `spot_at_trade`, `vol_at_trade`, `tau_years` columns to the trades DataFrame.
2. **Given** a settlement rule of "below", **When** fair prob is computed, **Then** the probability is inverted (1 - P(S_T > strike)).
3. **Given** `calibration_blend_weight > 0` and a calibration curve available from research, **When** fair prob is computed, **Then** the lognormal prob is blended with the empirical calibration curve.

### User Story 2 — Compute Trade Edge Accounting for Fees (Priority: P0)

As a researcher, I want to compute per-trade edge accounting for Polymarket fees so that I can assess whether a leader's trades have positive expected value.

**Acceptance Scenarios**:

1. **Given** a buy trade with `fair_prob=0.65, market_price=0.60, fee_rate=0.02`, **When** `compute_edge()` runs, **Then** edge = 0.65 - (0.60 + 0.02) = 0.03.
2. **Given** trades with edges, **When** `edge_summary()` runs, **Then** it returns `n_trades, favorable_pct, mean_edge, median_edge, std_edge, edge_per_dollar`.
3. **Given** edge_ticks, **When** computed, **Then** `edge_ticks = edge / tick_size` for Crank-compatible units.

### User Story 3 — Extract Leader-Level Aggregate Features (Priority: P0)

As a researcher, I want to compute aggregate features from a leader's trade history so that I can classify their strategy and assess copy-worthiness.

**Acceptance Scenarios**:

1. **Given** a leader's trades DataFrame, **When** `compute_leader_features()` runs, **Then** it returns 20+ features: holding time stats, momentum alignment, mean-reversion coupling, strike proximity, tau preference, vol regime preference, edge profile, win rate, payoff ratio, PnL skew.
2. **Given** extended features requested, **When** `compute_extended_leader_features()` runs, **Then** it adds 12 more features: trade size distribution, PnL quantiles, session entropy, buy ratio.

### User Story 4 — Classify Leader Strategy Family (Priority: P0)

As a researcher, I want to classify leaders into strategy families (directional, breakout, mean-reversion, barrier/range) so that I can understand their approach and assess copy survivability.

**Acceptance Scenarios**:

1. **Given** leader features, **When** `classify_leader()` runs with heuristics, **Then** it scores each family (A-D), normalizes scores, selects the primary family, and generates evidence strings.
2. **Given** an ONNX model available, **When** `classify_leader_ml()` runs, **Then** it uses the ONNX model for classification, falling back to heuristics if the model is unavailable.
3. **Given** classification result, **When** recommendation is computed, **Then** it returns "copy"/"dont_copy"/"uncertain" based on edge_positive_pct and mean_edge.

### User Story 5 — Assess Temporal Arbitrage Risk (Priority: P0)

As a researcher, I want to measure how much a leader's edge decays under copy latency so that I can distinguish robust strategies from latency-dependent ones.

**Acceptance Scenarios**:

1. **Given** a leader's trades, **When** `copy_survivability_curve()` runs, **Then** it simulates EV at delay steps 0..10 and returns (delays, ev_values).
2. **Given** the EV curve, **When** `temporal_arb_score()` classifies, **Then**: `latency_arb` if EV drops >50% by step 2, `copyable` if >50% survives step 5, `robust` if >80% survives step 10.
3. **Given** classification, **When** the result is serialized, **Then** `TemporalArbResult.to_dict()` includes delays, ev_curve, ev_decay_pct, classification, decay_at_2, decay_at_5.

### User Story 6 — Compute Leader Quality Score (Priority: P0)

As a researcher, I want a composite 0-100 quality score so that I can rank leaders for portfolio inclusion.

**Acceptance Scenarios**:

1. **Given** leader features, classification, temporal arb, and edge summary, **When** `compute_leader_quality()` runs, **Then** it computes a weighted composite: edge quality (30%), classification confidence (20%), temporal robustness (20%), win rate (15%), risk profile (15%).
2. **Given** research context available, **When** quality is computed, **Then** `venue_intelligence_modifier()` applies a ±5 point adjustment based on calibration, bias, and mispricing signals.
3. **Given** a score, **When** graded, **Then** A≥80, B≥65, C≥50, D≥35, F<35. Recommendations: strong_copy≥70 (non-latency-arb), copy≥50, monitor≥35, avoid<35.

### User Story 7 — Detect Red Flags in Leader Candidates (Priority: P0)

As a researcher, I want automated red flag detection so that suspicious leaders are flagged before portfolio inclusion.

**Acceptance Scenarios**:

1. **Given** a leader with win_rate=0.995 and trades_per_day=60, **When** red flag detection runs, **Then** the "spread_farmer" flag is raised.
2. **Given** a leader whose largest win is >60% of total PnL, **When** detected, **Then** "event_driven_spike" flag is raised (hard filter — status="filtered").
3. **Given** soft flags, **When** score penalty is computed, **Then** spread_bot=0.5x, volatile_drawdown=0.7x, inactive=0.7x.

### User Story 8 — Compute Drawdown Metrics and Equity Curve (Priority: P0)

As a researcher, I want to reconstruct a leader's equity curve and compute drawdown metrics so that I can assess risk characteristics.

**Acceptance Scenarios**:

1. **Given** PnL values and timestamps, **When** `compute_drawdown_metrics()` runs, **Then** it returns max_drawdown_pct, drawdown_duration_days, recovery_factor, drawdown_volatility, calmar_ratio, and classification.
2. **Given** max_drawdown < 20% and recovery_factor > 3.0, **When** classified, **Then** classification = "clean".
3. **Given** max_drawdown > 35% or recovery_factor < 1.5, **When** classified, **Then** classification = "volatile".

### User Story 9 — Generate Configuration Recommendations for Crank (Priority: P1)

As a researcher, I want automated deployment parameter recommendations so that Crank can be configured optimally for each leader.

**Acceptance Scenarios**:

1. **Given** edge summary, classification, temporal arb, and account stats, **When** `recommend_config()` runs, **Then** it returns drift_tier, min_liquidity, max_spread, throttle_target, daily_deploy_budget with rationale.
2. **Given** a robust temporal classification, **When** budget is computed, **Then** daily_deploy_budget = 10% of starting_equity.
3. **Given** a latency_arb classification, **When** budget is computed, **Then** daily_deploy_budget = 1% of starting_equity.

### User Story 10 — Optimize Multi-Leader Portfolio (Priority: P1)

As a researcher, I want to optimize portfolio weights across multiple leaders so that risk-adjusted returns are maximized under constraints.

**Acceptance Scenarios**:

1. **Given** expected edges and covariance matrix, **When** `optimize_portfolio()` runs, **Then** it maximizes expected_edge - lambda*risk via SLSQP with constraints: weights sum to 1, per-family cap, quality threshold.
2. **Given** a rebalance check, **When** weight shift exceeds `min_shift`, **Then** `check_rebalance()` returns True.
3. **Given** cross-venue optimization, **When** `optimize_cross_venue_portfolio()` runs, **Then** it applies max_venue_pct constraint (default 60%) in addition to standard portfolio constraints.

### User Story 11 — Track Portfolio Snapshots and Performance (Priority: P1)

As a researcher, I want portfolio state persisted and performance metrics computed so that I can track how the portfolio evolves over time.

**Acceptance Scenarios**:

1. **Given** a portfolio optimization result, **When** `record_snapshot()` is called, **Then** the weights, expected_edge, source, and timestamp are persisted to `timeseries.portfolio_snapshots`.
2. **Given** multiple snapshots, **When** `get_performance()` is called, **Then** it returns total_snapshots, total_rebalances, avg_leaders, avg_expected_edge, weight_stability.

### User Story 12 — Event-Driven Portfolio Rebalancing (Priority: P1)

As a researcher, I want the portfolio to rebalance automatically in response to events (regime changes, drift alerts, new leader discovery, trade settlements).

**Acceptance Scenarios**:

1. **Given** a regime_change event, **When** the rebalancing reactor processes it, **Then** it checks cooldown (300s default), dedup window (60s), and triggers rebalance if thresholds are met.
2. **Given** a rebalance within the cooldown period, **When** another trigger fires, **Then** the rebalance is skipped with `skipped_reason="cooldown"`.
3. **Given** `auto_execute=False`, **When** a rebalance is triggered, **Then** the reactor records the proposed new weights but does not execute.

### User Story 13 — Monitor Leader Drift and Health (Priority: P1)

As a researcher, I want continuous monitoring of leader health so that edge decay, classification drift, quality drops, and inactivity are detected early.

**Acceptance Scenarios**:

1. **Given** a leader whose favorable_pct drops below 50%, **When** `EdgeDecayDetector.check()` runs, **Then** it raises a "warning" severity alert.
2. **Given** a leader whose strategy family changes, **When** `ClassificationDriftDetector.check()` runs, **Then** it raises a "warning" alert.
3. **Given** a leader inactive for >24 hours, **When** `InactivityDetector.check()` runs, **Then** it raises an "info" or "warning" alert.

### User Story 14 — Track On-Chain Fund Migration (Priority: P1)

As a researcher, I want to detect when leaders move funds to new wallet addresses so that I can maintain tracking continuity across account migrations.

**Acceptance Scenarios**:

1. **Given** a leader address, **When** `migration_tracker` traces on-chain transfers, **Then** it identifies USDC.e, native USDC, conditional token, and POL transfers.
2. **Given** significant fund flows to a new address, **When** alias detection runs, **Then** it classifies the relationship (migrated, sister, possible, funding_source, fleet_member) with a confidence score.
3. **Given** a migration candidate, **When** the destination is analyzed, **Then** it identifies the venue (Polymarket, Kalshi, bridge, DEX, CEX_DEPOSIT).

### User Story 15 — Build Comprehensive Edge Analysis Bundle (Priority: P0)

As a researcher, I want the full analysis pipeline packaged as a validated POLYMARKET_EDGE bundle so that results are portable and auditable.

**Acceptance Scenarios**:

1. **Given** trade data and market metadata, **When** `build_polymarket_bundle()` runs, **Then** it produces a validated bundle with: edge_summary.json, fair_prob_stats.json, market_meta.json, account_stats.json, hypothesis_results.json, feature_contract.json, leader_classification.json, temporal_arb.json, config_recommendation.json, leader_quality.json, report.md, bundle.json.
2. **Given** the bundle, **When** `validate_bundle()` runs, **Then** it passes with zero errors.

### User Story 16 — Collect Training Data for ML Classifier (Priority: P2)

As a researcher, I want to collect weak labels from existing bundles so that I can train a supervised ML classifier to replace heuristic classification.

**Acceptance Scenarios**:

1. **Given** a directory of bundles, **When** `collect_weak_labels()` runs, **Then** it extracts address, label, label_int, confidence, and features from each bundle's classification JSON.
2. **Given** manual overrides, **When** `load_manual_overrides()` runs, **Then** override labels take precedence over heuristic labels.

### User Story 17 — Publish Crawler Results to Dragonfly (Priority: P1)

As an operator, I want crawler results published to Dragonfly (Redis-compatible) so that Crank can consume candidate lists in real-time.

**Acceptance Scenarios**:

1. **Given** scored candidates, **When** `CrawlerPublisher.publish_all()` runs, **Then** candidates JSON and pipeline status are written to Dragonfly keys with TTL, and a pub/sub notification is sent.
2. **Given** Dragonfly is unavailable, **When** publish is attempted, **Then** it fails gracefully (no crash).

## Requirements

### Functional Requirements — Fair Value & Edge

- **FR-001**: `lognormal_fair_prob(spot, strike, tau_years, sigma, mu)` MUST compute P(S_T > strike) under lognormal: `Φ((log(spot/strike) + (mu - σ²/2)·τ) / (σ·√τ))`.
- **FR-002**: `estimate_realized_vol(spot_prices, window)` MUST compute rolling realized vol using log returns with configurable annualization factor.
- **FR-003**: `compute_fair_probabilities()` MUST add `fair_prob, spot_at_trade, vol_at_trade, tau_years` columns. MUST invert for "below" settlement rules.
- **FR-004**: When `calibration_blend_weight > 0`, fair prob MUST blend: `(1-w)*lognormal + w*empirical_calibration`.
- **FR-005**: `compute_edge(fair_prob, market_price, side, fee_rate)` MUST compute: buy → `fair_prob - (market_price + fee)`, sell → `(market_price - fee) - fair_prob`.
- **FR-006**: `compute_trade_edges()` MUST add `edge`, `edge_ticks`, `favorable` columns to the DataFrame.
- **FR-007**: `edge_summary()` MUST return: `n_trades, favorable_pct, mean_edge, median_edge, std_edge, edge_per_dollar`, PnL favorable/adverse breakdown.

### Functional Requirements — Leader Features

- **FR-010**: `compute_leader_features()` MUST extract 20+ features: holding time (median, mean, CV), momentum alignment (correlation at 1/5/15 bars), mean-reversion coupling (z-score), strike proximity, tau preference, vol regime percentile, edge profile, win rate, payoff ratio, PnL skew.
- **FR-011**: `compute_extended_leader_features()` MUST add 12 features: trade size (mean, std, skew), PnL quantiles (Q25, Q50, Q75, IQR), session (count, entropy, trades per session), buy ratio.
- **FR-012**: `POLYMARKET_FEATURE_NAMES` MUST list 7 features: `strike_distance, strike_distance_pct, tau_years, time_decay_accel, fair_prob, edge, vol_regime_pctl`.
- **FR-013**: `EXTENDED_FEATURE_NAMES` MUST list 30 features (18 base + 12 extended).

### Functional Requirements — Classification

- **FR-020**: `classify_leader()` MUST score 4 families: A (directional), B (breakout), C (mean_reversion), D (barrier_range).
- **FR-021**: Family A detection: momentum correlation > 0.2 AND low holding time CV.
- **FR-022**: Family B detection: vol preference > 40% AND bursty timing (high CV).
- **FR-023**: Family C detection: reversion_score > 0.3 AND high win rate + low payoff ratio.
- **FR-024**: Family D detection: strike proximity < 0.1 AND short tau < 0.001 years.
- **FR-025**: Scores MUST be normalized to [0, 1] and primary family selected by highest score.
- **FR-026**: Recommendation MUST be "copy" if edge_positive_pct > 50% and mean_edge > 0, "dont_copy" if both fail, "uncertain" otherwise.
- **FR-027**: `classify_leader_ml()` MUST load ONNX model if available, fall back to heuristic, and set `method` field accordingly.
- **FR-028**: `ClassificationResult` MUST include: primary_family, primary_confidence, scores, evidence, recommendation, method.

### Functional Requirements — Temporal Arbitrage

- **FR-030**: `copy_survivability_curve()` MUST simulate EV at delay steps 0..max_delay_steps by shifting decision by d positions.
- **FR-031**: `temporal_arb_score()` MUST classify: `latency_arb` if EV drops >50% by step 2, `copyable` if >50% survives step 5, `robust` if >80% survives step 10.
- **FR-032**: `TemporalArbResult` MUST include: delays, ev_curve, ev_decay_pct, classification, decay_at_2, decay_at_5.

### Functional Requirements — Quality Scoring

- **FR-040**: Quality score MUST be 0–100 composite: edge quality (30%), classification confidence (20%), temporal robustness (20%), win rate (15%), risk profile (15%).
- **FR-041**: Edge quality component: mean_edge scaled 0–100 + favorable % bonus.
- **FR-042**: Temporal robustness component: robust=90, copyable=60+, latency_arb=10, uncertain=40.
- **FR-043**: Grade mapping: A≥80, B≥65, C≥50, D≥35, F<35.
- **FR-044**: Recommendation: strong_copy≥70 (non-latency-arb), copy≥50, monitor≥35, avoid<35.
- **FR-045**: `venue_intelligence_modifier()` MUST return ±5 points based on brier_score, ECE, calibration_mean_bias, maker-taker gap, taker mispricing.
- **FR-046**: `LeaderQualityScore` MUST include: score, grade, components dict, recommendation.

### Functional Requirements — Red Flags

- **FR-050**: `detect_red_flags()` MUST run 5 detectors: spread_farmer, event_driven_spike, dormant_profitable, volatile_drawdown, inactive.
- **FR-051**: Hard filters (event_driven_spike, dormant_profitable) MUST set status="filtered".
- **FR-052**: Soft flags MUST apply score penalties: spread_bot=0.5x, volatile_drawdown=0.7x, inactive=0.7x.
- **FR-053**: `RedFlagResult` MUST include: flags list, status, score_penalty.

### Functional Requirements — Drawdown

- **FR-060**: `compute_drawdown_metrics()` MUST compute: max_drawdown_pct, drawdown_duration_days, recovery_factor, drawdown_volatility, calmar_ratio.
- **FR-061**: Classification thresholds: clean if DD<20% AND recovery>3.0, volatile if DD>35% OR recovery<1.5, moderate otherwise.
- **FR-062**: Calmar ratio MUST be capped at 50.
- **FR-063**: `build_equity_curve()` MUST handle both camelCase and snake_case position field names.

### Functional Requirements — Configuration

- **FR-070**: `recommend_config()` MUST produce: drift_tier, min_liquidity, max_spread, throttle_target, daily_deploy_budget, rationale.
- **FR-071**: Drift tiers: large (mean_edge > 3%), moderate (> 2%), thin (> 1%).
- **FR-072**: Throttle target MUST be 2× observed rate, capped at 60 trades/hr.
- **FR-073**: Daily budget based on temporal classification: robust=10%, copyable=5%, latency_arb=1%, uncertain=3%.
- **FR-074**: `CrawlerConfig` MUST load from environment variables via `from_env()` with documented fallbacks.

### Functional Requirements — Portfolio

- **FR-080**: `optimize_portfolio()` MUST maximize `expected_edge - lambda*risk` via SLSQP with constraints: weights sum to 1, per-family cap, min quality.
- **FR-081**: `shrinkage_covariance()` MUST apply covariance shrinkage regularization.
- **FR-082**: `compute_leader_correlation_matrix()` MUST use bucketed edge time series with configurable bucket_hours.
- **FR-083**: `check_rebalance()` MUST return True when max absolute weight shift exceeds `min_shift`.
- **FR-084**: `optimize_cross_venue_portfolio()` MUST apply max_venue_pct constraint (default 60%) with synthetic cross-venue correlation (0.3 intra, 0.05 cross).
- **FR-085**: `PortfolioTracker.record_snapshot()` MUST persist to `timeseries.portfolio_snapshots`.
- **FR-086**: `PortfolioTracker.get_performance()` MUST compute: total_snapshots, total_rebalances, avg_leaders, avg_expected_edge, weight_stability.

### Functional Requirements — Rebalancing

- **FR-090**: `RebalancingReactor` MUST handle trigger types: regime_change, drift_alert, leader_discovered, trade_settled, manual.
- **FR-091**: Cooldown enforcement: minimum 300s (configurable) between rebalances.
- **FR-092**: Dedup window: ignore duplicate triggers within 60s (configurable) per trigger type.
- **FR-093**: Rebalance records MUST be persisted with: trigger, timestamp, executed flag, skipped_reason, old/new weights, weight_shift.
- **FR-094**: `auto_execute` flag controls whether rebalances are applied or only proposed.

### Functional Requirements — Monitoring

- **FR-100**: `EdgeDecayDetector` MUST alert on favorable_pct below threshold (warning) and negative mean_edge (critical).
- **FR-101**: `ClassificationDriftDetector` MUST alert on family change (warning) and confidence drop > threshold (info).
- **FR-102**: `QualityTrendDetector` MUST alert on quality drop > threshold from window max.
- **FR-103**: `InactivityDetector` MUST alert when last_analyzed_at exceeds max_inactive_hours.
- **FR-104**: `MonitorDB` MUST persist quality history, alerts, and analysis metadata.
- **FR-105**: `MonitorDB.acknowledge_alert()` MUST mark alerts as reviewed.

### Functional Requirements — Migration Tracking

- **FR-110**: System MUST trace on-chain transfers for: USDC.e, native USDC, conditional tokens, POL.
- **FR-111**: System MUST classify alias relationships: migrated, sister, possible, funding_source, fleet_member.
- **FR-112**: System MUST identify destination venues: Polymarket, Kalshi, bridge, DEX, CEX_DEPOSIT, unknown.
- **FR-113**: `FundTransfer` MUST record: tx_hash, block_number, timestamp, from/to addresses, asset_type, amount_raw, amount_usd, token_id, fee_amount_usd.
- **FR-114**: `MigrationCandidate` MUST include: source/destination addresses, relation, confidence, total_transferred_usd, transfer_count, asset_types.

### Functional Requirements — Data API

- **FR-120**: `LeaderboardEntry` MUST parse from Polymarket Data API response with fields: rank, proxy_wallet, pnl, vol.
- **FR-121**: `PositionEntry` MUST handle both camelCase and snake_case field variants from the API.
- **FR-122**: `TradeEntry` MUST parse from /trades endpoint with: condition_id, side, price, size, timestamp, title, outcome, transaction_hash.
- **FR-123**: System MUST support 3 API endpoints: Data API, CLOB API, Gamma API with configurable base URLs.

### Functional Requirements — Bundle

- **FR-130**: `build_polymarket_bundle()` MUST produce a validated POLYMARKET_EDGE bundle with all required artifacts.
- **FR-131**: Bundle MUST include: edge_summary.json, fair_prob_stats.json, market_meta.json, account_stats.json, hypothesis_results.json, feature_contract.json, leader_classification.json, temporal_arb.json, config_recommendation.json, leader_quality.json, report.md, bundle.json.

### Functional Requirements — Crawler Output

- **FR-140**: `CrawlerPublisher` MUST publish candidates and status to Dragonfly (Redis-compatible) with configurable key names and TTL.
- **FR-141**: `CrawlerPublisher` MUST send pub/sub notification on update.
- **FR-142**: Publisher MUST degrade gracefully if Dragonfly is unavailable.

### Non-Functional Requirements

- **NFR-001**: Fair probability computation MUST complete in < 100ms per trade for typical market metadata.
- **NFR-002**: Leader feature extraction MUST complete in < 1s for 10,000 trades.
- **NFR-003**: Portfolio optimization MUST complete in < 5s for 50 leaders.
- **NFR-004**: Monitoring checks MUST complete in < 500ms per leader.
- **NFR-005**: All monetary values (edge, PnL, fee, slippage) MUST use NUMERIC(18,9) in PostgreSQL.

## Key Entities

- **MarketMeta**: Market metadata (strike, expiry, settlement rule, tick size, fee rate).
- **ClassificationResult**: Strategy family classification with confidence, evidence, recommendation.
- **TemporalArbResult**: Copy survivability curve with delay-dependent EV decay.
- **LeaderQualityScore**: Composite 0–100 score with grade and recommendation.
- **DrawdownMetrics**: Equity curve risk characteristics (max DD, duration, recovery, Calmar).
- **RedFlagResult**: Multi-detector suspicious activity flags with score penalty.
- **ConfigRecommendation**: Crank deployment parameters (drift tier, liquidity, budget).
- **PortfolioAllocation**: Optimized weights with diversification ratio and family exposure.
- **RebalanceRecord**: Event-triggered rebalance with trigger, weights, and execution status.
- **Alert**: Drift/health alert with address, type, severity, message.
- **FundTransfer**: On-chain transfer record with asset type, amount, and addresses.
- **MigrationCandidate**: Wallet alias relationship with confidence and transfer statistics.
- **ScoredCandidate**: Fully evaluated leader candidate from crawler pipeline.

## Dependencies

- **Spec 001 (Discovery)**: Discovery pipeline (`discovery.py`, `discovery_db.py`) — covered separately.
- **Spec 005 (Export)**: BundleWriter, validate_bundle, BundleType.POLYMARKET_EDGE for bundle packaging.
- **Spec 006 (Inference)**: `features.py` imports trade feature functions from inference module.
- **Spec 007 (Features)**: `config.py` exports research_features section keyed by VENUE_FEATURE_KEYS.
- **Crank (cross-repo)**: ConfigRecommendation parameters consumed by Crank's control loop. CrawlerPublisher writes to Dragonfly for Crank consumption.
- **Research module**: fair_value.py blends with calibration curves; research_context.py queries feature store.
- **Event bus**: DiscoveryPipeline emits LEADER_DISCOVERED; RebalancingReactor subscribes to multiple events.
- **Database**: 8+ PostgreSQL tables across discovery, reputation, quality, alerts, portfolio, rebalance.

## Success Criteria

- **SC-001**: Fair probability matches analytical lognormal model for known inputs.
- **SC-002**: Edge computation correctly accounts for fees on both buy and sell sides.
- **SC-003**: Leader classification assigns reasonable families to synthetic leader profiles.
- **SC-004**: Temporal arb correctly classifies known latency-dependent vs robust profiles.
- **SC-005**: Quality score components sum to 100% weight and produce scores in [0, 100].
- **SC-006**: Red flag detectors catch all defined patterns without false positives on clean leaders.
- **SC-007**: Portfolio optimization respects all constraints (weight sum, family cap, quality threshold).
- **SC-008**: Rebalancing reactor enforces cooldown and dedup windows correctly.
- **SC-009**: Migration tracker correctly identifies ERC20 and ERC1155 transfers on Polygon.

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- `migration_tracker.py` is the largest file (1381 lines) — handles ERC20/ERC1155 log parsing, RPC fallbacks, and complex alias detection heuristics.
- `data_api.py` (~32KB) handles 3 separate API endpoints with varying JSON schemas (camelCase/snake_case) and must parse gracefully.
- `crawler.py` (~26KB) orchestrates the full discovery pipeline — tightly coupled to data_api, drawdown, red_flags, leader_features, classification, temporal_arb, quality.
- Portfolio optimization uses scipy SLSQP — may not find global optimum for non-convex constraint sets.
- `shrinkage_covariance()` uses Ledoit-Wolf-style shrinkage — implementation should be validated against known benchmarks.
- `CrawlerPublisher` uses Redis-compatible Dragonfly — connection pooling and error handling are critical for production stability.
- `venue_intelligence_modifier()` thresholds (brier < 0.15 → +2.5, etc.) are hand-tuned — should be validated against historical performance.
- `leader_model.py` has optional LightGBM dependency — falls back to RandomForest if not installed.
