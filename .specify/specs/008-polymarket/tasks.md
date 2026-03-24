# Tasks: 008-polymarket

## Review Backfilled Spec

- [ ] **TASK-008-001**: Review 17 user stories for accuracy — confirm all reflect intended behavior. Pay special attention to fair value model (lognormal assumptions), quality score weights, and config recommender thresholds.
- [ ] **TASK-008-002**: Verify lognormal fair probability formula matches financial convention — confirm P(S_T > strike) is the correct orientation for Polymarket binary markets.
- [ ] **TASK-008-003**: Confirm calibration_blend_weight=0.0 default is intentional — verify whether research calibration integration is opt-in or should be enabled by default.
- [ ] **TASK-008-004**: Review quality score component weights (30/20/20/15/15) — verify these were tuned against backtest performance, not arbitrary.
- [ ] **TASK-008-005**: Verify venue_intelligence_modifier thresholds (brier<0.15→+2.5, etc.) are calibrated against historical performance.
- [ ] **TASK-008-006**: Confirm red flag thresholds (spread_bot win_rate≥0.99, event_driven largest_win/total>0.60) are appropriate for production.
- [ ] **TASK-008-007**: Mark spec status as "Draft" or "Approved" after review.

## Identified Gaps (from backfill analysis)

- [ ] **TASK-008-010**: **Missing test coverage for fair_value.py** — no dedicated test file. `lognormal_fair_prob()`, `estimate_realized_vol()`, and `compute_fair_probabilities()` are tested indirectly via edge tests, but no tests for: formula correctness against analytical solutions, settlement rule inversion, calibration blending math, tau=0 edge case, negative vol handling. Priority: P1 (fair value is the foundation of edge computation).
- [ ] **TASK-008-011**: **Missing test coverage for drawdown.py** — no dedicated test file. `compute_drawdown_metrics()`, `build_equity_curve()`, classification thresholds, recovery_factor, Calmar ratio are untested directly. Priority: P1 (drawdown metrics feed quality scoring and red flags).
- [ ] **TASK-008-012**: **Missing test coverage for temporal_arb.py** — no dedicated test file. `copy_survivability_curve()` delay simulation, EV computation, classification thresholds (50%@step2, 50%@step5, 80%@step10) are untested. Priority: P1 (temporal arb classification directly gates copy/no-copy decisions).
- [ ] **TASK-008-013**: **Missing test coverage for portfolio.py** — no dedicated test file. `optimize_portfolio()` SLSQP optimization, constraint satisfaction (weight sum, family cap), `shrinkage_covariance()`, `compute_leader_correlation_matrix()` are untested. Priority: P1 (portfolio optimization controls capital allocation).
- [ ] **TASK-008-014**: **Missing test coverage for cross_venue_portfolio.py** — no dedicated test file. Cross-venue merging, venue exposure tracking, synthetic cross-venue correlation, max_venue_pct constraint are untested. Priority: P2.
- [ ] **TASK-008-015**: **Missing test coverage for portfolio_tracker.py** — no dedicated test file. Snapshot persistence, performance computation (weight_stability, avg_expected_edge), latest snapshot retrieval are untested. Priority: P2.
- [ ] **TASK-008-016**: **Missing test coverage for rebalancing.py** — no dedicated test file. Cooldown enforcement, dedup window, trigger type handling, auto_execute logic, rebalance record persistence are untested. Priority: P1 (rebalancing controls live portfolio changes).
- [ ] **TASK-008-017**: **Missing test coverage for monitor.py** — no dedicated test file. 4 detector classes (EdgeDecay, ClassificationDrift, QualityTrend, Inactivity), `run_monitor_check()` aggregation, alert severity logic are untested. Priority: P1 (monitoring is the health gate for live leaders).
- [ ] **TASK-008-018**: **Missing test coverage for monitor_db.py** — no dedicated test file. Quality history persistence, alert recording, acknowledgment, analysis meta upsert are untested. Priority: P2.
- [ ] **TASK-008-019**: **Missing test coverage for crawler.py** — crawler orchestrator has no end-to-end test. `ScoredCandidate` assembly, gate threshold enforcement, red flag integration are untested. Priority: P1 (crawler is the entry point for all leader discovery).
- [ ] **TASK-008-020**: **Missing test coverage for crawler_output.py** — no test for Dragonfly publishing. Graceful degradation when Dragonfly unavailable is untested. Priority: P2.
- [ ] **TASK-008-021**: **Missing test coverage for data_api.py** — no test for API response parsing. `LeaderboardEntry.from_api()`, `PositionEntry.from_api()` (camelCase/snake_case handling), `TradeEntry.from_api()`, `ClosedPositionEntry` are untested. Priority: P2 (data parsing errors silently corrupt downstream analysis).
- [ ] **TASK-008-022**: **Missing test coverage for training_data.py** — no test for `collect_weak_labels()` or `load_manual_overrides()`. Priority: P2.
- [ ] **TASK-008-023**: **No Prometheus metrics for portfolio/monitoring/rebalancing** — no counters for: portfolio optimization runs, rebalance triggers, monitor alerts, quality score distributions. Priority: P3.
- [ ] **TASK-008-024**: **migration_tracker.py should be split** — at 1381 lines, it handles RPC clients, ERC20/ERC1155 parsing, alias detection, and destination classification. Consider splitting into ~4 focused modules. Priority: P3.
- [ ] **TASK-008-025**: **No integration test for full analysis pipeline** — `build_polymarket_bundle()` exercises the full pipeline but only via bundle test. No integration test validates the end-to-end flow from API data → bundle with realistic synthetic data. Priority: P2.

## Cross-Spec Dependencies

- [ ] **TASK-008-026**: Validate POLYMARKET_EDGE bundle REQUIRED_FILES with Spec 005 — confirm artifact_schema.py lists all 12+ required files for POLYMARKET_EDGE bundles. Cross-reference TASK-005-021.
- [ ] **TASK-008-027**: Validate ConfigRecommendation schema with Crank — confirm drift_tier, min_liquidity, max_spread, throttle_target, daily_deploy_budget are consumed by Crank's control loop. Cross-reference Crank repo.
- [ ] **TASK-008-028**: Validate Dragonfly key schema with Crank — confirm candidates_key and pipeline_key names/TTLs match Crank's expected Redis keys.
- [ ] **TASK-008-029**: Coordinate quality score weight changes with Crank — if component weights (30/20/20/15/15) change, Crank's leader selection logic may need updating.
- [ ] **TASK-008-030**: Ensure discovery pipeline (Spec 001) correctly feeds into monitor.py and rebalancing.py — verify LEADER_DISCOVERED events trigger monitor initialization and rebalance evaluation.
