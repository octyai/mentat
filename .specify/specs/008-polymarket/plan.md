# Implementation Plan: Polymarket Leader Analysis & Portfolio Management

**Branch**: `008-polymarket` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

The polymarket module is Mentat's largest domain-specific system (~34 files, ~52KB). It implements the full lifecycle of prediction market leader analysis: data collection via Polymarket APIs, fair value modeling, edge computation, leader feature extraction, strategy classification, temporal arbitrage assessment, quality scoring, red flag detection, portfolio optimization, rebalancing, monitoring, and on-chain migration tracking. It produces artifacts consumed by Crank for live copy-trading execution and publishes leader candidates to Dragonfly for real-time consumption.

## Technical Context

**Language/Version**: Python 3.12+, NumPy, Pandas, SciPy, scikit-learn, LightGBM (optional), onnxruntime, Redis/Dragonfly
**Primary Dependencies**:
- `scipy.stats` — lognormal CDF for fair probability
- `scipy.optimize` — SLSQP for portfolio optimization
- `numpy/pandas` — numerical computation, DataFrames
- `sklearn` — DecisionTree, RandomForest, StandardScaler
- `lightgbm` — optional ML classifier (fallback to RandomForest)
- `onnxruntime` — ONNX model inference for ML classification
- `redis` — Dragonfly (Redis-compatible) for crawler output publishing
- `mentat.export.*` — BundleWriter, validate_bundle, BundleType
- `mentat.inference.*` — trade feature functions
- `mentat.feature_store` — venue intelligence signals
- `mentat.api.event_bus` — LEADER_DISCOVERED events
- `mentat.api.prometheus` — DISCOVERY_CANDIDATES, LEADER_REPUTATION_SCORE

**Performance Goals**: Fair prob < 100ms/trade. Features < 1s/10k trades. Portfolio optimization < 5s/50 leaders. Monitoring < 500ms/leader.

## Architecture

### Module Structure

```
src/mentat/polymarket/
├── __init__.py               # Re-exports

# Fair Value & Edge (Core Probability Model)
├── fair_value.py             # Lognormal fair prob + calibration blend
├── edge.py                   # Per-trade edge with fee accounting
├── features.py               # Polymarket-specific feature engineering

# Leader Analysis (Feature Extraction → Classification → Scoring)
├── leader_features.py        # 20+ aggregate leader features
├── extended_features.py      # 12 additional ML features
├── classifier.py             # Strategy family classification (heuristic + ML)
├── leader_model.py           # LightGBM multiclass classifier training
├── leader_quality.py         # Composite 0-100 quality score
├── temporal_arb.py           # Copy survivability / latency analysis

# Risk Assessment
├── drawdown.py               # Equity curve + drawdown metrics
├── red_flags.py              # Multi-detector suspicious activity pipeline
├── research_context.py       # Venue intelligence from feature store

# Configuration
├── config_recommender.py     # Crank deployment parameter generation
├── crawler_config.py         # Crawler thresholds + API config

# Data Collection
├── data_api.py               # Polymarket API clients (Data, CLOB, Gamma)
├── crawler.py                # Full discovery pipeline orchestrator
├── crawler_output.py         # Dragonfly (Redis) publishing

# Discovery & Reputation (Spec 001 + Phase 14)
├── discovery.py              # Automated discovery pipeline [Spec 001]
├── discovery_db.py           # Discovery DB persistence [Spec 001]
├── reputation.py             # EWMA reputation engine [Phase 14]
├── reputation_db.py          # Reputation DB persistence [Phase 14]

# Portfolio Management
├── portfolio.py              # Multi-leader portfolio optimization
├── portfolio_tracker.py      # Portfolio state snapshots + performance
├── cross_venue_portfolio.py  # Cross-venue aggregation + optimization
├── rebalancing.py            # Event-driven rebalancing reactor

# Monitoring
├── monitor.py                # Drift detection (4 independent detectors)
├── monitor_db.py             # Monitoring DB persistence

# On-Chain Analysis
├── migration_tracker.py      # Fund migration + wallet alias detection

# Training Data
├── training_data.py          # Weak label collection for ML classifier
├── bundle.py                 # POLYMARKET_EDGE bundle builder
```

### Analysis Pipeline Flow

```
Polymarket APIs (Data, CLOB, Gamma)
  │
  v
[1] Data Collection (data_api.py)
  │ LeaderboardEntry, PositionEntry, TradeEntry, ClosedPositionEntry
  │
  v
[2] Equity Curve & Drawdown (drawdown.py)
  │ build_equity_curve() → compute_drawdown_metrics()
  │ → DrawdownMetrics (max_dd, duration, recovery, Calmar, classification)
  │
  v
[3] Red Flag Detection (red_flags.py)
  │ 5 detectors: spread_farmer, event_driven_spike, dormant_profitable,
  │ volatile_drawdown, inactive
  │ → RedFlagResult (flags, status, score_penalty)
  │
  v
[4] Fair Value & Edge (fair_value.py, edge.py)
  │ lognormal_fair_prob() → compute_trade_edges()
  │ Optional: calibration blend from research module
  │ → edge_summary (n_trades, favorable_pct, mean_edge, ...)
  │
  v
[5] Feature Engineering (features.py, leader_features.py, extended_features.py)
  │ Trade-level: 7 Polymarket features (strike_distance, tau, fair_prob, edge, vol_regime)
  │ Leader-level: 20+ aggregate features (momentum, reversion, timing, risk)
  │ Extended: 30 features for ML (distributions, quantiles, sessions)
  │
  v
[6] Strategy Classification (classifier.py, leader_model.py)
  │ Heuristic: score A(directional), B(breakout), C(mean_reversion), D(barrier)
  │ ML: ONNX inference → fallback to heuristic
  │ → ClassificationResult (family, confidence, evidence, recommendation)
  │
  v
[7] Temporal Arbitrage (temporal_arb.py)
  │ copy_survivability_curve() → temporal_arb_score()
  │ → TemporalArbResult (classification: robust/copyable/latency_arb)
  │
  v
[8] Quality Scoring (leader_quality.py, research_context.py)
  │ Composite 0-100: edge(30%) + confidence(20%) + temporal(20%) + win(15%) + risk(15%)
  │ + venue_intelligence_modifier (±5 pts from research feature store)
  │ → LeaderQualityScore (score, grade A-F, recommendation)
  │
  v
[9] Configuration (config_recommender.py)
  │ recommend_config() → drift_tier, liquidity, spread, throttle, budget
  │ → ConfigRecommendation (for Crank deployment)
  │
  v
[10] Bundle Assembly (bundle.py)
  │ build_polymarket_bundle() → POLYMARKET_EDGE validated bundle
  │ → 12+ JSON artifacts + report.md + bundle.json
```

### Portfolio Management Flow

```
Scored Candidates (from crawler)
  │
  v
[1] Edge Time Series (portfolio.py)
  │ compute_leader_correlation_matrix() → bucketed correlations
  │ shrinkage_covariance() → regularized covariance
  │
  v
[2] Portfolio Optimization (portfolio.py)
  │ optimize_portfolio() → SLSQP: max(edge - λ*risk)
  │ Constraints: Σw=1, family cap, quality threshold
  │ → PortfolioAllocation (weights, diversification_ratio)
  │
  v
[3] Cross-Venue Extension (cross_venue_portfolio.py)
  │ build_cross_venue_cache() → merge leaders across venues
  │ optimize_cross_venue_portfolio() → venue-aware optimization
  │ → PortfolioAllocation with venue exposure tracking
  │
  v
[4] Snapshot Persistence (portfolio_tracker.py)
  │ record_snapshot() → timeseries.portfolio_snapshots
  │ get_performance() → aggregate metrics
  │
  v
[5] Event-Driven Rebalancing (rebalancing.py)
  │ Triggers: regime_change, drift_alert, leader_discovered, trade_settled
  │ Guards: cooldown (300s), dedup window (60s), min_weight_shift
  │ → RebalanceRecord (trigger, weights, executed)
```

### Monitoring Architecture

```
┌─────────────────────────────────────────────┐
│              Monitoring Pipeline              │
│                                               │
│  ┌───────────────┐  ┌─────────────────────┐  │
│  │EdgeDecayDetect│  │ClassificationDrift   │  │
│  │favorable_pct  │  │family change, conf   │  │
│  │mean_edge      │  │drop                  │  │
│  └───────┬───────┘  └──────────┬──────────┘  │
│          │                      │              │
│  ┌───────┴───────┐  ┌──────────┴──────────┐  │
│  │QualityTrend   │  │InactivityDetector    │  │
│  │quality drop > │  │last_analyzed_at >    │  │
│  │threshold      │  │max_inactive_hours    │  │
│  └───────┬───────┘  └──────────┬──────────┘  │
│          │                      │              │
│          v                      v              │
│  ┌─────────────────────────────────────────┐  │
│  │         run_monitor_check()             │  │
│  │  → List[Alert] (info/warning/critical)  │  │
│  └────────────────────┬────────────────────┘  │
│                       │                        │
│                       v                        │
│  ┌─────────────────────────────────────────┐  │
│  │    MonitorDB.record_alert()             │  │
│  │    timeseries.quality_history            │  │
│  │    timeseries.alerts                     │  │
│  │    mentat.analysis_meta                  │  │
│  └─────────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
```

### Database Schema

```
PostgreSQL Tables:
├── mentat.discovered_leaders        [Spec 001]
├── mentat.leader_reputation         [Phase 14]
├── mentat.analysis_meta             [Monitor]
├── timeseries.discovery_run_log     [Spec 001]
├── timeseries.reputation_history    [Phase 14]
├── timeseries.quality_history       [Monitor]
├── timeseries.alerts                [Monitor]
├── timeseries.portfolio_snapshots   [Portfolio]
└── timeseries.rebalance_records     [Rebalancing]
```

### Key Design Decisions

1. **Heuristic + ML dual classification**: Heuristic rules provide transparent, auditable classification. ML model provides higher accuracy when trained. `classify_leader_ml()` tries ONNX first, falls back to heuristic — ensuring classification always works even without a trained model.

2. **Lognormal fair value with calibration blend**: The lognormal model provides a principled theoretical baseline. The `calibration_blend_weight` parameter allows gradual incorporation of empirical calibration curves from research without abandoning the theoretical foundation.

3. **Venue intelligence as additive modifier**: Quality scoring uses a multiplicative composite (weighted sum) plus an additive modifier (±5 pts) from research context. This prevents research signals from dominating the score while still providing useful differentiation.

4. **Multi-detector red flag architecture**: Independent detectors with separate thresholds enable fine-grained tuning. Hard filters (event_driven_spike, dormant_profitable) prevent known-bad patterns from entering the portfolio. Soft flags (spread_bot, volatile_drawdown) reduce quality scores without full rejection.

5. **Event-driven rebalancing with safety guards**: Cooldown (300s) prevents thrashing. Dedup window (60s) prevents duplicate triggers. `auto_execute=False` default requires explicit opt-in for automated execution — appropriate for production trading.

6. **Cross-venue synthetic correlation**: Because leaders across venues don't trade the same instruments, correlation must be estimated. Using 0.3 intra-venue and 0.05 cross-venue priors with shrinkage provides reasonable estimates without requiring matched trade data.

7. **Dragonfly publishing for Crank consumption**: Crank needs real-time candidate lists. Dragonfly (Redis-compatible) provides pub/sub notification and TTL-based key expiry. Graceful degradation ensures the system continues if Dragonfly is unavailable.

8. **EWMA reputation with regime-conditional decay**: Calm markets (alpha=0.05) weight history heavily. Crisis markets (alpha=0.20) adapt quickly to new information. This matches the intuition that leader quality signals are more informative during regime transitions.

## Project Structure

```text
src/mentat/polymarket/
    fair_value.py           ~221 lines  — lognormal fair prob + calibration
    edge.py                 ~125 lines  — per-trade edge with fees
    features.py             ~112 lines  — Polymarket-specific features
    leader_features.py      ~132 lines  — 20+ aggregate leader features
    extended_features.py    ~143 lines  — 30 ML features
    classifier.py           ~245 lines  — 4-family classification
    leader_model.py         ~100+ lines — LightGBM/RF training
    leader_quality.py       ~155 lines  — composite quality score
    temporal_arb.py         ~161 lines  — copy survivability
    drawdown.py             ~236 lines  — equity curve + metrics
    red_flags.py            ~149 lines  — 5 suspicious activity detectors
    research_context.py     ~159 lines  — venue intelligence from feature store
    config_recommender.py   ~137 lines  — Crank config parameters
    crawler_config.py       ~150 lines  — crawler thresholds
    data_api.py             ~150+ lines — API clients (Data, CLOB, Gamma)
    crawler.py              ~100+ lines — discovery orchestrator
    crawler_output.py       ~120 lines  — Dragonfly publishing
    portfolio.py            ~100+ lines — SLSQP portfolio optimization
    portfolio_tracker.py    ~183 lines  — snapshot persistence
    cross_venue_portfolio.py ~219 lines — cross-venue optimization
    rebalancing.py          ~100+ lines — event-driven rebalancing
    monitor.py              ~289 lines  — 4 drift detectors
    monitor_db.py           ~183 lines  — monitoring DB persistence
    migration_tracker.py    ~1381 lines — on-chain fund tracing
    training_data.py         ~86 lines  — weak label collection
    bundle.py               ~310 lines  — POLYMARKET_EDGE bundle

tests/
    test_polymarket_edge.py          ~351 lines  — edge computation, summaries
    test_polymarket_leader.py        ~307 lines  — features, classification, quality
    test_polymarket_config.py        ~240 lines  — config recommender
    test_polymarket_api.py           ~298 lines  — API endpoints
    test_discovery_pipeline.py       ~523 lines  — discovery cycle, events, DB
    test_reputation.py               ~588 lines  — EWMA, decay, trend, history
    test_reputation_api.py           ~165 lines  — reputation API
    test_research_context.py         ~292 lines  — feature store, modifier
    test_leader_ml.py                ~254 lines  — LightGBM, CV, ONNX
    test_migration_tracker.py        ~319 lines  — on-chain tracing
    test_copy_trading_backtest.py    ~775 lines  — backtest execution
    test_migrations.py               ~334 lines  — DB schema migrations
```

## Dependencies

- **Spec 001 (Discovery)**: discovery.py + discovery_db.py (separate spec).
- **Spec 005 (Export)**: BundleWriter, validate_bundle, BundleType.POLYMARKET_EDGE.
- **Spec 006 (Inference)**: Trade feature functions for feature engineering.
- **Spec 007 (Features)**: VENUE_FEATURE_KEYS for research feature config.
- **Crank (cross-repo)**: ConfigRecommendation parameters, Dragonfly candidate lists.
- **Event bus**: LEADER_DISCOVERED events, rebalancing triggers.
- **Feature store**: Venue intelligence signals for quality scoring.
- **Database**: 9 PostgreSQL tables across 5 schemas.

## Testing

- **Unit tests**: ~200+ tests across 12 test files
- **Critical invariants**: edge computation (fee accounting), classification (family assignment), quality (score bounds), red flags (threshold enforcement), portfolio (constraint satisfaction), rebalancing (cooldown/dedup)
- **Edge tests**: Fee math, favorable trade logic, edge summary aggregation
- **Leader tests**: Feature extraction, classification evidence, quality components
- **Reputation tests**: EWMA update, regime decay, trend computation, DB roundtrip
- **Migration tests**: On-chain transfer parsing, asset type detection, alias classification
- **API tests**: Endpoint contracts, response schemas, error handling

## Future Considerations

- `migration_tracker.py` (1381 lines) should be split into smaller modules: transfer parsing, alias detection, RPC client, destination classification.
- `data_api.py` handles 3 APIs with varying schemas — consider a unified response normalization layer.
- Portfolio optimization via SLSQP may miss global optima — consider adding convex relaxation or global optimization fallback.
- `shrinkage_covariance()` implementation should be validated against sklearn's LedoitWolf.
- `venue_intelligence_modifier()` thresholds are hand-tuned — should be validated against backtest performance.
- No Prometheus metrics for portfolio optimization, rebalancing, or monitoring.
- `CrawlerPublisher` should consider connection pooling for high-frequency updates.
- Training data collection (`collect_weak_labels`) is one-shot — consider streaming label collection.
