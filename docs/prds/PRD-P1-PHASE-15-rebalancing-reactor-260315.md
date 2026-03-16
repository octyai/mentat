# PRD: Rebalancing Reactor (Event-Driven)

**ID:** M-PRD-127
**Priority:** P1
**Phase scope:** Phase 15 — Wave 2 (Track C, depends on Wave 1)
**Status:** Pending
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Mentat tracks leaders, constructs portfolios, and measures attribution, but portfolio rebalancing is currently manual: operators monitor drift alerts and regime changes, then decide to rebuild allocations. Phase 15 Wave 1 delivers cross-venue portfolio construction and automated leader discovery; this PRD completes the loop by implementing an event-driven reactor that subscribes to key events (regime shifts, drift alerts, new leaders, settled trades) and automatically triggers portfolio rebalancing when conditions change.

The reactor enforces a cooldown period to prevent thrashing (minimum 5 minutes between rebalances), prioritizes triggers (regime change > drift alert > new leader > settled trade), audits all rebalance decisions to SQLite, and exposes metrics/status endpoints for monitoring.

### Existing infrastructure used

- `CrossVenuePortfolioBuilder` (M-PRD-125) — optimizes portfolio, returns `CrossVenuePortfolioAllocation`
- `EventBus` (Dragonfly, `src/mentat/api/dragonfly_subscriber.py`) — subscribe to regime/drift/leader/trade events
- `CrankStateCache` — live regime state, volatility estimates
- `LeaderReputation` (`src/mentat/polymarket/leader_quality.py`) — current leader scores for weighting
- `ExecutionDB` — query leader metrics, store rebalance audit trail
- `Prometheus` (`src/mentat/api/prometheus.py`) — emit metrics

---

## Phase Scope

Implement event-driven rebalancing reactor with cooldown, priority-based triggering, and audit logging.

### Key changes

| Component | Change |
|-----------|--------|
| **RebalancingReactor class** | New background reactor subscribing to 5 event types; maintains cooldown state; implements priority queue for triggers |
| **Event subscriptions** | Subscribe to: `CRANK_REGIME_CHANGED`, `DRIFT_ALERT`, `CRANK_WALLET_INTEL`, `TRADE_SETTLED`, `LEADER_DISCOVERED` |
| **Trigger priority** | P1: regime_change (portfolio math now invalid); P2: drift_alert (quality degradation); P3: new_leader (new opportunity); P4: settled_trade (minor rebalance) |
| **Cooldown logic** | Min 300 seconds between rebalances (configurable); skip triggers during cooldown; log why skipped |
| **SQLite audit table** | Record all rebalance decisions: trigger, timestamp, leaders included, weights, rationale |
| **API endpoints** | `GET /api/rebalancing/status` (live state), `GET /api/rebalancing/history` (paginated audit), `POST /api/rebalancing/configure` (update cooldown, thresholds) |
| **New EventTypes** | `REBALANCE_TRIGGERED` (decision made), `REBALANCE_COMPLETED` (optimization finished) |
| **Prometheus metrics** | `mentat_rebalance_total` (counter by trigger), `mentat_rebalance_cooldown_skipped_total` (counter), `mentat_rebalance_duration_ms` (histogram), `mentat_rebalance_weight_delta_avg` (gauge for portfolio churn) |

### Data contracts

```python
@dataclass
class RebalanceTrigger:
    """Event that initiated a rebalance check."""
    trigger_type: str  # 'regime_change', 'drift_alert', 'new_leader', 'settled_trade'
    severity: int  # 1=highest, 4=lowest
    event_data: dict  # event-specific payload
    triggered_at_ms: int

@dataclass
class RebalanceDecision:
    """Outcome of evaluating whether to rebalance."""
    rebalance_id: str
    trigger: RebalanceTrigger
    decision: str  # 'REBALANCE', 'SKIP_COOLDOWN', 'SKIP_NO_CHANGE', 'SKIP_ERROR'
    previous_allocation: CrossVenuePortfolioAllocation | None
    new_allocation: CrossVenuePortfolioAllocation | None
    weight_deltas: dict[str, float]  # leader_address -> |new_weight - old_weight|
    avg_weight_delta: float  # mean absolute change
    max_weight_delta: float  # max single leader change
    rationale: str  # human-readable reason
    executed_at_ms: int

@dataclass
class RebalancingReactorStatus:
    """Live state of reactor."""
    enabled: bool
    cooldown_seconds: int
    last_rebalance_at_ms: int | None
    next_rebalance_eligible_at_ms: int | None
    pending_triggers: list[RebalanceTrigger]  # queued but waiting for cooldown
    total_rebalances: int
    total_rebalances_skipped_cooldown: int
    current_allocation: CrossVenuePortfolioAllocation | None
```

### Reactor logic

```python
class RebalancingReactor:
    def __init__(self, portfolio_builder, event_bus, db, config):
        self.portfolio_builder = portfolio_builder
        self.event_bus = event_bus
        self.db = db
        self.config = config
        self.last_rebalance_ms = None
        self.trigger_queue = PriorityQueue()  # sorted by severity
        self.current_allocation = None

    async def start(self):
        """Subscribe to all trigger events."""
        self.event_bus.subscribe('CRANK_REGIME_CHANGED', self.on_regime_changed)
        self.event_bus.subscribe('DRIFT_ALERT', self.on_drift_alert)
        self.event_bus.subscribe('LEADER_DISCOVERED', self.on_new_leader)
        self.event_bus.subscribe('TRADE_SETTLED', self.on_trade_settled)
        self.event_bus.subscribe('CRANK_WALLET_INTEL', self.on_wallet_intel)
        # Background task: process trigger queue
        asyncio.create_task(self.process_triggers())

    async def on_regime_changed(self, event):
        """High priority: regime model validity changed."""
        trigger = RebalanceTrigger(
            trigger_type='regime_change',
            severity=1,
            event_data=event,
            triggered_at_ms=event.get('timestamp_ms')
        )
        self.trigger_queue.put((trigger.severity, trigger))

    async def on_drift_alert(self, event):
        """Medium priority: leader quality degraded."""
        trigger = RebalanceTrigger(
            trigger_type='drift_alert',
            severity=2,
            event_data=event,
            triggered_at_ms=event.get('timestamp_ms')
        )
        self.trigger_queue.put((trigger.severity, trigger))

    async def on_new_leader(self, event):
        """Medium-low priority: new trading opportunity."""
        trigger = RebalanceTrigger(
            trigger_type='new_leader',
            severity=3,
            event_data=event,
            triggered_at_ms=event.get('timestamp_ms')
        )
        self.trigger_queue.put((trigger.severity, trigger))

    async def on_trade_settled(self, event):
        """Low priority: executed trade settled."""
        # Only trigger if settlement_pnl > threshold (e.g., > 100 bps loss)
        if abs(event.get('pnl_bps', 0)) > 100:
            trigger = RebalanceTrigger(
                trigger_type='settled_trade',
                severity=4,
                event_data=event,
                triggered_at_ms=event.get('timestamp_ms')
            )
            self.trigger_queue.put((trigger.severity, trigger))

    async def on_wallet_intel(self, event):
        """Optional: leader wallet activity changed."""
        # May downrank a leader; trigger rebalance if large position
        pass

    async def process_triggers(self):
        """Main loop: dequeue triggers, check cooldown, rebalance if needed."""
        while True:
            try:
                severity, trigger = self.trigger_queue.get(timeout=1)

                now_ms = int(time.time() * 1000)
                cooldown_ms = self.config.cooldown_seconds * 1000
                eligible_at_ms = (self.last_rebalance_ms or 0) + cooldown_ms

                if now_ms < eligible_at_ms:
                    # Still in cooldown
                    decision = RebalanceDecision(
                        rebalance_id=uuid.uuid4().hex,
                        trigger=trigger,
                        decision='SKIP_COOLDOWN',
                        previous_allocation=self.current_allocation,
                        new_allocation=None,
                        weight_deltas={},
                        avg_weight_delta=0.0,
                        max_weight_delta=0.0,
                        rationale=f"Cooldown in effect; eligible at {eligible_at_ms - now_ms}ms",
                        executed_at_ms=now_ms
                    )
                    self.db.insert_rebalance_decision(decision)
                    prometheus.counter('mentat_rebalance_cooldown_skipped_total').inc()
                    continue

                # Attempt rebalance
                try:
                    new_alloc = await self.portfolio_builder.optimize(
                        include_new_leaders=trigger.trigger_type == 'new_leader'
                    )

                    # Check if allocation changed significantly
                    old_weights = {
                        l['address']: w
                        for l, w in zip(
                            self.current_allocation.leaders,
                            self.current_allocation.weights.values()
                        )
                    } if self.current_allocation else {}
                    new_weights = new_alloc.weights

                    weight_deltas = {
                        addr: abs(new_weights.get(addr, 0) - old_weights.get(addr, 0))
                        for addr in set(list(old_weights.keys()) + list(new_weights.keys()))
                    }
                    avg_delta = sum(weight_deltas.values()) / len(weight_deltas) if weight_deltas else 0.0
                    max_delta = max(weight_deltas.values()) if weight_deltas else 0.0

                    # Publish events
                    self.event_bus.publish('REBALANCE_TRIGGERED', {
                        'trigger_type': trigger.trigger_type,
                        'trigger_data': trigger.event_data,
                        'timestamp_ms': now_ms
                    })

                    self.event_bus.publish('REBALANCE_COMPLETED', {
                        'allocation': new_alloc.to_dict(),
                        'weight_deltas': weight_deltas,
                        'timestamp_ms': now_ms
                    })

                    decision = RebalanceDecision(
                        rebalance_id=uuid.uuid4().hex,
                        trigger=trigger,
                        decision='REBALANCE',
                        previous_allocation=self.current_allocation,
                        new_allocation=new_alloc,
                        weight_deltas=weight_deltas,
                        avg_weight_delta=avg_delta,
                        max_weight_delta=max_delta,
                        rationale=f"Triggered by {trigger.trigger_type}; max delta {max_delta:.1%}",
                        executed_at_ms=now_ms
                    )
                    self.db.insert_rebalance_decision(decision)
                    self.current_allocation = new_alloc
                    self.last_rebalance_ms = now_ms
                    prometheus.counter('mentat_rebalance_total',
                        {'trigger': trigger.trigger_type}).inc()

                except Exception as e:
                    logger.error(f"Rebalance failed: {e}")
                    decision = RebalanceDecision(
                        rebalance_id=uuid.uuid4().hex,
                        trigger=trigger,
                        decision='SKIP_ERROR',
                        previous_allocation=self.current_allocation,
                        new_allocation=None,
                        weight_deltas={},
                        avg_weight_delta=0.0,
                        max_weight_delta=0.0,
                        rationale=f"Optimization error: {str(e)}",
                        executed_at_ms=now_ms
                    )
                    self.db.insert_rebalance_decision(decision)

            except queue.Empty:
                await asyncio.sleep(0.1)
            except Exception as e:
                logger.error(f"Reactor loop error: {e}")
                await asyncio.sleep(1)
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/rebalancing/status` | Current reactor state (`RebalancingReactorStatus` JSON) |
| `GET` | `/api/rebalancing/history` | Paginated audit log (query params: `limit=50`, `offset=0`, `trigger_type=optional`); returns `list[RebalanceDecision]` |
| `POST` | `/api/rebalancing/configure` | Update reactor config (body: `{ "cooldown_seconds": 300, "enabled": true, ... }`) |

### SQLite schema

```sql
-- Audit trail for rebalance decisions
CREATE TABLE IF NOT EXISTS rebalance_decisions (
    rebalance_id TEXT PRIMARY KEY,
    trigger_type TEXT NOT NULL,  -- 'regime_change', 'drift_alert', 'new_leader', 'settled_trade'
    trigger_data_json TEXT,
    decision TEXT NOT NULL,  -- 'REBALANCE', 'SKIP_COOLDOWN', 'SKIP_NO_CHANGE', 'SKIP_ERROR'
    previous_allocation_json TEXT,  -- CrossVenuePortfolioAllocation serialized
    new_allocation_json TEXT,
    weight_deltas_json TEXT,  -- dict[str, float]
    avg_weight_delta REAL,
    max_weight_delta REAL,
    rationale TEXT,
    executed_at_ms INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(rebalance_id)
);
CREATE INDEX IF NOT EXISTS idx_rebalance_trigger ON rebalance_decisions(trigger_type);
CREATE INDEX IF NOT EXISTS idx_rebalance_decision ON rebalance_decisions(decision);
CREATE INDEX IF NOT EXISTS idx_rebalance_ts ON rebalance_decisions(executed_at_ms DESC);
```

### Configuration

```yaml
# config.yaml
rebalancing:
  enabled: true
  cooldown_seconds: 300  # 5 minutes between rebalances
  trigger_thresholds:
    regime_change: true  # always trigger on regime shift
    drift_alert_quality_delta: -0.1  # trigger if leader quality drops > 10%
    new_leader_min_confidence: 0.75  # trigger for new leaders > 75% confidence
    settled_trade_pnl_bps_threshold: 100  # trigger if |pnl| > 100 bps
  auto_execute: true  # if false, triggers only queue; manual approval needed
  max_weight_delta_pct: 0.15  # warn if rebalance moves > 15% per leader
```

---

## Non-goals

- Live execution of rebalance (reactor computes, human or external system executes)
- Risk hedging within rebalances (risk is managed via portfolio constraints)
- Machine learning on trigger patterns (audit trail enables future ML)
- Cross-repo rebalance propagation (Crank will read allocation via API if needed)

---

## Acceptance Criteria

- `RebalancingReactor` class implements event subscription for 5 event types
- Cooldown enforced: no rebalance within `cooldown_seconds` of last rebalance
- Trigger priority respected: regime_change > drift_alert > new_leader > settled_trade
- Rebalance decisions persisted to SQLite; query-able by trigger type and decision
- 3 API endpoints functional: status, history, configure
- 2 new EventTypes defined and published: `REBALANCE_TRIGGERED`, `REBALANCE_COMPLETED`
- Prometheus counters incremented: `mentat_rebalance_total` (by trigger), `mentat_rebalance_cooldown_skipped_total`
- Configuration respected: `enabled`, `cooldown_seconds`, `trigger_thresholds`, `auto_execute`
- Unit tests cover: event handling, cooldown logic, priority queue, audit persistence, error handling

---

## Risks

| Risk | Mitigation |
|------|------------|
| Rebalance optimization fails; reactor stuck | Wrapped in try-except; emit SKIP_ERROR decision; continue processing other triggers |
| Event bus flooded with same trigger; trigger queue grows unbounded | Deduplicate triggers (e.g., same regime_change within 60s = single trigger) |
| Cooldown too conservative; portfolio stale; cooldown too aggressive; thrashing | Make configurable; monitor via `mentat_rebalance_total` and `mentat_rebalance_weight_delta_avg` |
| New leader trigger happens during cooldown; opportunity missed | Log as SKIP_COOLDOWN; human can manually trigger `POST /api/rebalancing/configure` to reset cooldown |
| Rebalance changes portfolio significantly; hits max_weight_delta threshold | Log warning; emit metric; allow manual override via configure endpoint |

---

## Cross-Repo Work Items

- `[repo: crank]` If crank subscribes to `REBALANCE_COMPLETED` events, it can react to portfolio changes (e.g., adjust execution budgets)

---

## Dependencies

- M-PRD-125 (Phase 15): Cross-Venue Portfolio Construction — must have optimizer
- M-PRD-126 (Phase 15): Leader Discovery Pipeline — must emit `LEADER_DISCOVERED` events
- M-PRD-122 (Phase 14): Execution Quality Attribution — attribution informs drift detection
- M-PRD-123 (Phase 14): Leader Reputation & Decay — reputation scores used in rebalance weighting
