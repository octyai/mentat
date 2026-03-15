# PRD: Strategy Artifact Consumption (M-PRD-032)

**Priority:** P0-3 | **Phase:** 3b | **Last updated:** 2026-03-03

---

## Context / Problem

Phase 2 produces `StrategySpec` artifacts but there is no registry, versioning lifecycle, feature-contract bridge, or validation endpoint. Crank cannot discover or consume strategies programmatically. This PRD closes the research→execution loop.

## Phase scope

Phase 3b only. Builds on Phase 2 strategy inference outputs.

## Non-goals

- Live strategy execution (Crank responsibility)
- Strategy backtesting (existing backtest infrastructure)
- A/B testing between strategies

## Requirements

### P0

1. `StrategyStatus` enum (draft → validated → active → retired) with transition validation
2. `StrategyRegistry` class: scan artifacts dir, list/get/update status
3. `FeatureMapping` dataclass bridging strategy feature names to runtime vectors
4. `validate_strategy()` dry-run pipeline checking bundle integrity
5. API endpoints: `GET /api/strategies`, `GET /api/strategies/{id}`, `POST /api/strategies/{id}/activate`, `POST /api/strategies/{id}/validate`

## Interfaces / Contracts

- `strategy_spec.json` gains `status` and `compatibility_version` fields
- `feature_mapping.json` added to STRATEGY_ARTIFACT required files
- API returns JSON; status transitions enforced server-side

## Acceptance criteria

- [ ] StrategySpec has status + compatibility_version fields
- [ ] Status transitions validated (draft→validated→active→retired, no backward)
- [ ] FeatureMapping round-trips to/from JSON
- [ ] StrategyRegistry scans, lists, gets, updates status on disk
- [ ] feature_mapping.json emitted by build_strategy_artifact_bundle()
- [ ] feature_mapping.json in REQUIRED_FILES for STRATEGY_ARTIFACT
- [ ] GET /api/strategies returns list, supports ?status= filter
- [ ] GET /api/strategies/{id} returns detail with spec
- [ ] POST activate validates transition, returns 400 on invalid
- [ ] POST validate returns dry-run result with checks/errors
- [ ] 24 tests pass

## Risks

- Strategy spec schema change requires Crank-side PRD update
- Registry performance on large artifact directories (mitigated: scan on demand)

## Milestones

| PRDM# | Description | Tasks | Tests |
|--------|-------------|-------|-------|
| PRDM1 | Versioning, registry, feature mapping | 6 | 14 |
| PRDM2 | API endpoints + dry-run validation | 5 | 10 |
