# PRDS — Phase 17 Repo Rollup

**Phase:** 17 — Research Data Integration
**Date:** 2026-03-16
**Status:** Complete

---

## PRDs

| ID | Priority | Track | Description | Status |
|----|----------|-------|-------------|--------|
| M-PRD-131 | P0 | A | [Research Data Integration](PRD-P0-PHASE-17-research-data-integration-260316.md) | Complete |

## Milestones

| Milestone | Parent | Phases | Status |
|-----------|--------|--------|--------|
| Phase A: Foundation | M-PRD-131 | Module scaffold, NormalizedMarket, common ABCs | Complete |
| Phase B: Indexers | M-PRD-131 | Kalshi + Polymarket indexers, blockchain decoder | Complete |
| Phase C: Analysis Framework | M-PRD-131 | 22 analyses, AnalysisRegistry | Complete |
| Phase D: Integration Wiring | M-PRD-131 | API, event bus, scheduler, Prometheus, governance | Complete |
| Phase E: Feature & Calibration Bridges | M-PRD-131 | Feature bridge DSL, calibration curve, API endpoints | Complete |
| Phase F: On-Chain Attribution Bridge | M-PRD-131 | Fee enrichment, accuracy metrics, API endpoint | Complete |
| Phase G: Block Resolver & FPMM Indexer | M-PRD-131 | Block timestamps, FPMM decoder, normalization, storage read | Complete |

**Totals:** 1 PRD, 7 phases, 221 tests passing.

---

## Dependency Graph

```
Phase A: Foundation                    → Complete ✓
  ↓
Phase B: Indexers                      → Complete ✓
  ↓
Phase C: Analysis Framework            → Complete ✓
  ↓
Phase D: Integration Wiring            → Complete ✓
  ↓ (parallel)
Phase E: Feature & Calibration Bridges → Complete ✓
Phase F: On-Chain Attribution Bridge   → Complete ✓
Phase G: Block Resolver & FPMM Indexer → Complete ✓
```

### Dependency table

| Phase | Depends On | Reason |
|-------|-----------|--------|
| A: Foundation | — | Standalone scaffold |
| B: Indexers | Phase A | Needs common ABCs, NormalizedMarket type |
| C: Analysis | Phase B | Analyses query data collected by indexers |
| D: Integration | Phase C | API/event bus wraps analysis + indexer registries |
| E: Bridges | Phase D | Feature publishing uses analysis API; calibration wired into run endpoint |
| F: Attribution | Phase B, D | Uses blockchain trade models; wired into execution attribution endpoint |
| G: Block/FPMM | Phase B | Block resolver needs PolygonClient; FPMM indexer uses blockchain.py patterns |

---

## Features by Phase

### Phase A: Foundation
Module scaffold (`src/mentat/research/`), `NormalizedMarket` dataclass in `venues/types.py`, common ABCs (Analysis, Indexer, ParquetStorage, ChartConfig, HTTP retry client), `pyproject.toml` optional dep groups.

### Phase B: Indexers
Kalshi research client (full enumeration, pagination, auth, rate limiting), Kalshi trades + markets indexers. Polymarket research client (Gamma + Data API), blockchain trade decoder (PolygonClient, OrderFilled events, CTF Exchange + NegRisk contracts). IndexerRegistry with auto-discovery.

### Phase C: Analysis Framework
AnalysisRegistry with auto-discovery. 22 analyses: win_rate_by_price, ev_yes_vs_no, statistical_tests, maker_vs_taker_returns, mispricing_by_price, returns_by_hour, volume_over_time, vwap_by_hour, trade_size_by_role, yes_vs_no_by_price, meta_stats, longshot_volume_share_over_time, calibration_deviation_over_time, win_rate_by_trade_size, polymarket_trades_over_time, polymarket_volume_over_time, polymarket_win_rate_by_price, win_rate_by_price_animated, maker_taker_gap_over_time, maker_returns_by_direction, maker_taker_returns_by_category, maker_win_rate_by_direction.

### Phase D: Integration Wiring
API endpoints: GET/POST `/api/research/analyses/*`, `/api/research/indexers/*`. Event bus: 4 new event types. Scheduler: `research_backfill` job (disabled by default). Prometheus: 4 metrics. Governance event bridge: 4 audit mappings.

### Phase E: Feature & Calibration Bridges
`feature_bridge.py`: 20+ feature specs with extractor DSL (`metadata.key`, `data.agg(column)`), auto-publish from analysis runs, lineage tracking, `research_analysis_v1` feature set. `calibration_bridge.py`: CalibrationCurve from win_rate_by_price, IDW interpolation blended with market price, per-venue singleton cache. API: calibration, features, feature registration endpoints.

### Phase F: On-Chain Attribution Bridge
`attribution_bridge.py`: enrich execution trades with ground-truth on-chain fees (uint256 → USDC conversion), transaction hash matching, batch enrichment with match count. `compute_fee_accuracy()`: MAE, MRE, total estimated vs on-chain comparison. API: GET `/api/research/fee-accuracy`. Attribution endpoint wired with on-chain enrichment attempt.

### Phase G: Block Timestamp Resolver & FPMM Indexer
`blocks.py`: `BlockTimestampResolver` with 2-level cache (LRU in-memory + atomic JSON disk persistence). `resolve()`, `bulk_resolve()`, `resolve_trades()` — lazy web3 construction, deduplicating RPC calls, recovers from corrupt cache files. `fpmm.py`: `FPMMTradesIndexer` for legacy Polymarket Fixed Product Market Maker events — decodes FPMMBuy/FPMMSell events with per-address contract cache, cursor-based resumable backfill, concurrent chunk fetching, parquet output. `normalize_fpmm_trade()` adapter with `legacy_fpmm` flag. `ParquetStorage.read()` for generic subdirectory parquet concatenation. Registry wiring for `polymarket_fpmm_trades` (behind web3 optional dep).

---

## Test Summary

| Test file | Count | Focus |
|-----------|-------|-------|
| test_research_adapters.py | 59 | Model conversion: Kalshi/Polymarket/blockchain → NormalizedTrade/NormalizedMarket |
| test_research_analysis.py | 31 | Analysis registry, output schemas, fixture data |
| test_research_integration.py | 25 | API endpoints, event bus, Prometheus, scheduler |
| test_research_feature_bridge.py | 45 | Feature extraction DSL, registration, publishing, calibration curve |
| test_attribution_bridge.py | 29 | USDC conversion, trade enrichment, fee accuracy, attribution integration |
| test_blocks_fpmm.py | 32 | Block resolver (memory/disk/LRU), FPMM model, normalization, storage read, FPMM indexer |
| **Total** | **221** | All passing, zero regressions |

---

## Source

- **External repo:** [Jon-Becker/prediction-market-analysis](https://github.com/Jon-Becker/prediction-market-analysis) (MIT license, 2.2k stars)
- **Integration type:** Fork + adapt as `mentat.research` module
- **Overlap:** ~15% (venue clients for same exchanges); ~85% complementary (data collection, blockchain, market research)
- **Unique value:** Bulk historical data collection, on-chain trade decoding, DuckDB analytics, 20+ market microstructure analyses, 36 GiB pre-collected dataset
