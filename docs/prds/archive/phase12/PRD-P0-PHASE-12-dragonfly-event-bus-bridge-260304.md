# PRD-P0-PHASE-12: Dragonfly Event Bus Bridge

**Priority:** P0
**Phase:** 12
**Status:** IN PROGRESS
**Last Updated:** 2026-03-04
**Cross-repo:** crank `docs/prds/PRD-P0-PHASE-12-dragonfly-data-bus-contract-260304.md`

## Summary
Bidirectional Dragonfly integration: Mentat publishes events to `crank:mentat_events`
AND subscribes to 7 Crank channels for order fills, regime changes, risk state,
strategy events, wallet intel, market discovery, and copytrade decisions.

## Scope
- Add `redis[hiredis]` optional dependency
- DragonflyBridge class (`src/mentat/api/dragonfly.py`) — publish path
- DragonflySubscriber (`src/mentat/api/dragonfly_subscriber.py`) — subscribe path
- CrankStateCache for latest Crank state (regime, risk, markets, etc.)
- 6 channel handlers routing messages to subsystems
- Modify EventBus.publish() to dual-write to Dragonfly
- Environment config: `DRAGONFLY_URL`, `MENTAT_DRAGONFLY_SUBSCRIBE_CHANNELS`
- Graceful degradation: system works without Dragonfly

## Channel Contract
| Channel | Direction | Content |
|---|---|---|
| crank:mentat_events | Mentat → Crank | All 30 EventBus events |
| crank:orders | Crank → Mentat | Order fills, rejections, settlements |
| crank:regime | Crank → Mentat | Regime classification changes |
| crank:risk | Crank → Mentat | Risk state (drawdown, daily loss) |
| crank:strategy_events | Crank → Mentat | Strategy signals, backtests |
| crank:wallet_intel | Crank → Mentat | Leader wallet trades |
| crank:market_discovery | Crank → Mentat | Market metadata updates |
| crank:copytrade | Crank → Mentat | Copytrade decisions/fills |

## Acceptance Criteria — Publish (Phase 12a)
- [x] `redis[hiredis]` in optional dependencies
- [x] DragonflyBridge publishes events asynchronously
- [x] EventBus dual-writes when bridge is configured
- [x] Graceful fallback when Dragonfly is unavailable
- [x] Fire-and-forget (no blocking on publish failures)
- [x] DRAGONFLY_URL in environment config
- [x] Existing tests pass unchanged

## Acceptance Criteria — Subscribe (Phase 12b)
- [x] Channel/key constants for all 7 Crank channels + 5 snapshot keys
- [x] 7 new CRANK_* EventTypes in EventBus
- [x] CrankStateCache with thread-safe regime/risk/markets/copytrade/wallet_intel access
- [x] 6 channel handlers + CopytradeHandler route messages correctly
- [x] DragonflySubscriber daemon thread with exponential backoff reconnect
- [x] Bootstrap snapshots from Dragonfly on startup
- [x] Lifespan integration (init/bootstrap/start/shutdown)
- [x] GET /api/dragonfly/subscriber/status endpoint
- [x] GET /api/dragonfly/state endpoint
- [x] EVENT_AUDIT_MAP extended for 7 new event types
- [x] Prometheus metrics: DRAGONFLY_MESSAGES_RECEIVED, DRAGONFLY_SUBSCRIBER_RECONNECTS
- [x] MENTAT_DRAGONFLY_SUBSCRIBE_CHANNELS env var for channel filtering
- [x] ~15 new tests covering all subscriber functionality
- [x] All existing tests pass with updated assertions
