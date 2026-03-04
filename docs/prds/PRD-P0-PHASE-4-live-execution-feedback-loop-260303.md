# PRD (P0) — Live Execution Feedback Loop & Human-Gated Retraining (Mentat)

**Doc ID:** M-PRD-037
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Completed
**Owner:** Mentat
**Component:** `mentat` (execution tracking / retraining)
**Feeds:** Crank execution results (ExecutionResult POSTs), prediction records (model_predicted_score), trade settlement updates
**Last updated:** 2026-03-03

---

## 1. Problem statement

Phase 3 leader analysis provides point-in-time snapshots of leader quality and strategy classification. Once Crank begins copying a leader's signals, there is currently no feedback loop connecting **actual executed trades** back to the model's original predictions. This creates a blind spot:

1. **Live vs. backtest mismatch** — a leader's strategy may perform differently in live execution than historical backtest (slippage, fills, market impact).
2. **Prediction quality unknown** — the model makes a prediction (e.g., "quality=0.82"), but we never verify whether that prediction was accurate when the trade executes.
3. **Model drift undetected** — the model learns from historical data but receives no signal about whether its predictions remain valid in real time.
4. **No human gate on retraining** — if drift is detected, there is no controlled process to review data, approve retraining, and validate the updated model before deployment.

Without this feedback loop, Crank may continue following degraded models without operator oversight, accumulating losses silently.

---

## 2. Goals

### 2.1 Phase 4 goals (this PRD)

1. **[P0]** Execution ingestion layer: Crank POSTs `ExecutionResult` records (trade details, fills, settlement status) to Mentat after fills occur; Mentat records prediction context (`model_predicted_score`, `signal_ts_ms`) on ingestion.
2. **[P0]** SQLite-backed execution tracking (`ExecutionDB`): persist execution results, prediction records, and periodic performance snapshots.
3. **[P0]** Live-vs-backtest comparison: compare live execution metrics (PnL, Sharpe, win rate, consecutive losses) against backtest baseline; compute **degradation severity** (none/mild/moderate/severe) based on performance ratio threshold.
4. **[P0]** Drift detection for live execution: two detectors:
   - **LivePerformanceDriftDetector** — triggers when performance ratio falls below `performance_ratio_critical` (e.g., 0.30 = live PnL is 30% of backtest).
   - **PredictionAccuracyDriftDetector** — triggers when prediction accuracy (directional match: predicted vs. realized) falls below `min_prediction_accuracy` (e.g., 0.45 = 45% accuracy).
5. **[P0]** Human-gated retraining triggers: `RetrainingQueue` with explicit request lifecycle (pending_approval → approved → completed/rejected); retraining NEVER auto-runs; operators must manually approve or reject.
6. **[P0]** Four API endpoints: POST trades, PATCH settlement, GET execution metrics, GET live-vs-backtest comparison, GET drift check, POST retraining request approval.

### 2.2 Non-goals

- Automated retraining without human approval (all retraining must be operator-reviewed).
- Real-time streaming ingestion (batch POST after fills is acceptable).
- Multi-venue execution tracking in Phase 4 (Polymarket only; other venues in Phase 3b or later).
- Model deployment automation (approval is recorded; deployment is out of scope).
- Prediction explainability or attribution (performance metrics only).

---

## 3. Data requirements

### 3.1 Inputs (from Crank after execution)

Crank POSTs to `/api/execution/trades`:
- `trade_id` — unique identifier for the executed trade.
- `leader_address` — which leader was copied.
- `market_id` — market on which trade was executed.
- `side` — buy or sell.
- `quantity` — shares/contracts filled.
- `fill_price` — actual execution price.
- `timestamp_ms` — execution timestamp (milliseconds).
- `model_predicted_score` — the prediction value from Mentat's model (e.g., probability, score).
- `signal_ts_ms` — when Mentat made the prediction (for latency tracking).
- `realized_outcome` — optional, filled in on settlement (e.g., +5 PnL, -2 PnL).

PATCH `/api/execution/{trade_id}/settle`:
- `realized_pnl` — actual profit/loss on settlement.
- `settlement_ts_ms` — when settlement occurred.

### 3.2 Persistence (ExecutionDB — SQLite)

Tables:
- `execution_results(trade_id, leader_address, market_id, side, quantity, fill_price, timestamp_ms, realized_pnl, settlement_ts_ms)` — executed trades.
- `prediction_records(trade_id, model_predicted_score, signal_ts_ms, prediction_ts_ms, prediction_latency_ms)` — prediction context for each trade.
- `model_performance_snapshots(snapshot_id, leader_address, timestamp_ms, live_pnl, backtest_pnl, live_sharpe, backtest_sharpe, live_win_rate, backtest_win_rate, performance_ratio, degradation_severity, snapshot_note)` — periodic performance summary.

---

## 4. Module design

### 4.1 Locations

- `src/mentat/execution/__init__.py` — module init and exports.
- `src/mentat/execution/schema.py` — `ExecutionResult`, `PredictionRecord`, `PerformanceSnapshot` dataclasses.
- `src/mentat/execution/db.py` — `ExecutionDB` class with full CRUD.
- `src/mentat/execution/tracker.py` — `ExecutionTracker` class; `compare_live_vs_backtest()` logic; `build_performance_snapshot()`.
- `src/mentat/execution/drift_detector.py` — `LivePerformanceDriftDetector`, `PredictionAccuracyDriftDetector`.
- `src/mentat/execution/retraining.py` — `RetrainingRequest`, `RetrainingQueue` class; `maybe_trigger_retraining()`.
- `src/mentat/polymarket/monitor.py` — updated with execution thresholds in `MonitorConfig`.
- `src/mentat/api/app.py` — new execution-related endpoints.

### 4.2 Dataclasses

**ExecutionResult** (`schema.py`):
```python
@dataclass
class ExecutionResult:
    trade_id: str
    leader_address: str
    market_id: str
    side: Literal["buy", "sell"]
    quantity: float
    fill_price: float
    timestamp_ms: int
    realized_pnl: Optional[float] = None
    settlement_ts_ms: Optional[int] = None
    ingested_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
```

**PredictionRecord** (`schema.py`):
```python
@dataclass
class PredictionRecord:
    trade_id: str
    model_predicted_score: float
    signal_ts_ms: int
    prediction_ts_ms: int
    prediction_latency_ms: int
```

**LiveVsBacktestComparison** (`tracker.py`):
```python
@dataclass
class LiveVsBacktestComparison:
    leader_address: str
    timestamp_ms: int
    live_pnl: float
    backtest_pnl: float
    live_sharpe: float
    backtest_sharpe: float
    live_win_rate: float
    backtest_win_rate: float
    performance_ratio: float  # live_pnl / backtest_pnl
    degradation_severity: Literal["none", "mild", "moderate", "severe"]
    trades_count: int
```

**RetrainingRequest** (`retraining.py`):
```python
@dataclass
class RetrainingRequest:
    id: str  # uuid4
    leader_address: str
    triggered_by: str  # detector name or "manual"
    triggered_at: str  # ISO 8601
    drift_reason: str  # human-readable description
    status: Literal["pending_approval", "approved", "rejected", "completed"] = "pending_approval"
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    completed_at: Optional[str] = None
    rejection_reason: Optional[str] = None
```

### 4.3 ExecutionDB methods

| Method | Description |
|--------|-------------|
| `__init__(db_path)` | Open/create SQLite DB; run schema migrations |
| `upsert_execution(execution_result)` | Insert or update ExecutionResult row |
| `get_execution(trade_id)` | Return ExecutionResult or None |
| `list_executions(leader_address, since_ts, limit)` | Query trades for a leader with filters |
| `insert_prediction_record(prediction_record)` | Persist PredictionRecord |
| `get_prediction_record(trade_id)` | Return PredictionRecord or None |
| `upsert_performance_snapshot(snapshot)` | Insert or replace PerformanceSnapshot |
| `get_performance_snapshots(leader_address, limit)` | Return recent snapshots ordered by timestamp |
| `get_unsettled_trades(leader_address)` | Return ExecutionResult rows where realized_pnl is NULL |
| `settle_trade(trade_id, realized_pnl, settlement_ts_ms)` | Update realized_pnl and settlement_ts_ms |

### 4.4 ExecutionTracker class

```python
class ExecutionTracker:
    def __init__(self, db: ExecutionDB):
        self.db = db

    def compare_live_vs_backtest(
        self,
        leader_address: str,
        backtest_pnl: float,
        backtest_sharpe: float,
        backtest_win_rate: float,
        days_lookback: int = 7
    ) -> LiveVsBacktestComparison

    def build_performance_snapshot(
        self,
        leader_address: str,
        backtest_pnl: float,
        backtest_sharpe: float,
        backtest_win_rate: float,
        note: str = ""
    ) -> PerformanceSnapshot
```

**compare_live_vs_backtest logic:**
```
live_trades = list_executions(leader_address, since_ts = now - days_lookback)
live_pnl = sum(trade.realized_pnl for trade in live_trades where realized_pnl is not None)
live_sharpe = compute_sharpe(live_trades)
live_win_rate = count(realized_pnl > 0) / count(realized_pnl is not None)

performance_ratio = live_pnl / backtest_pnl  (clamp to [0, inf]; safe div by zero)

degradation_severity:
  if performance_ratio >= 0.9: "none"
  elif performance_ratio >= 0.6: "mild"
  elif performance_ratio >= 0.3: "moderate"
  else: "severe"

return LiveVsBacktestComparison(...)
```

### 4.5 Detector classes

```python
class LivePerformanceDriftDetector:
    def check(
        self,
        leader_address: str,
        db: ExecutionDB,
        config: MonitorConfig
    ) -> list[Alert]

class PredictionAccuracyDriftDetector:
    def check(
        self,
        leader_address: str,
        db: ExecutionDB,
        config: MonitorConfig
    ) -> list[Alert]
```

Both follow the existing `check()` interface and return `list[Alert]` (from polymarket monitor).

### 4.6 RetrainingQueue class

```python
class RetrainingQueue:
    def __init__(self, db_path: str):
        # Create SQLite DB with retraining_requests table

    def insert_request(self, request: RetrainingRequest) -> str
        # Return request.id

    def get_request(self, request_id: str) -> Optional[RetrainingRequest]

    def list_pending(self, leader_address: Optional[str] = None) -> list[RetrainingRequest]

    def approve(self, request_id: str, approved_by: str) -> RetrainingRequest
        # Set status to "approved", record approved_by and approved_at

    def reject(self, request_id: str, rejection_reason: str) -> RetrainingRequest
        # Set status to "rejected", record rejection_reason

    def mark_completed(self, request_id: str) -> RetrainingRequest
        # Set status to "completed", record completed_at
```

### 4.7 Orchestrator and human gate

```python
def maybe_trigger_retraining(
    leader_address: str,
    db: ExecutionDB,
    retraining_queue: RetrainingQueue,
    config: MonitorConfig,
    drift_reason: str,
    triggered_by: str = "drift_detector"
) -> Optional[RetrainingRequest]:
    """
    Check if retraining should be queued.
    Always returns a RetrainingRequest with status='pending_approval'.
    NEVER auto-runs training.
    """
    # Check if min_trades threshold is met
    trades = db.list_executions(leader_address, limit=config.retraining_min_trades + 1)
    if len(trades) < config.retraining_min_trades:
        return None  # Not enough trades; skip

    # Create request and insert into queue
    request = RetrainingRequest(
        id=uuid4(),
        leader_address=leader_address,
        triggered_by=triggered_by,
        triggered_at=datetime.utcnow().isoformat(),
        drift_reason=drift_reason
    )
    retraining_queue.insert_request(request)
    return request
```

---

## 5. Execution monitoring logic

### LivePerformanceDriftDetector

```
live_trades = list_executions(leader_address, since last execution monitor check)
live_pnl = sum(trade.realized_pnl for trade where realized_pnl is not None)

if live_pnl is None or no settled trades:
    return []  # Skip; no data yet

performance_ratio = live_pnl / config.backtest_baseline_pnl
if performance_ratio < config.performance_ratio_critical:
    fire "critical" alert with message: "Live PnL {live_pnl} is {performance_ratio:.1%} of backtest baseline"
elif performance_ratio < config.performance_ratio_warning:
    fire "warning" alert with message: "Live PnL {live_pnl} is {performance_ratio:.1%} of backtest baseline"
else:
    return []
```

### PredictionAccuracyDriftDetector

```
settled_trades = list_executions(leader_address, where realized_pnl is not None, limit=recent_N)
if not settled_trades:
    return []

hits = 0
for trade in settled_trades:
    pred_record = get_prediction_record(trade.trade_id)
    if pred_record is None:
        continue

    # Simple directional accuracy: predicted > 0.5 should match realized_pnl > 0
    predicted_direction = pred_record.model_predicted_score > 0.5
    realized_direction = trade.realized_pnl > 0
    if predicted_direction == realized_direction:
        hits += 1

accuracy = hits / len(settled_trades)

if accuracy < config.min_prediction_accuracy:
    fire "critical" alert with message: "Prediction accuracy {accuracy:.2%} below minimum {config.min_prediction_accuracy:.2%}"
else:
    return []
```

---

## 6. API contract

### POST /api/execution/trades

Ingest execution result and prediction context.

**Request body:**
```json
{
  "trade_id": "trade_abc123",
  "leader_address": "0x1234...",
  "market_id": "polymarket_xyz",
  "side": "buy",
  "quantity": 100.0,
  "fill_price": 0.52,
  "timestamp_ms": 1709472000000,
  "model_predicted_score": 0.78,
  "signal_ts_ms": 1709471990000,
  "realized_outcome": null
}
```

**Response:** `201 Created`
```json
{
  "trade_id": "trade_abc123",
  "ingested_at": "2026-03-03T10:00:00Z"
}
```

**Error codes:**
- `400` — missing required fields or invalid types.
- `409` — trade_id already exists.

### PATCH /api/execution/{trade_id}/settle

Update trade settlement and realized PnL.

**Request body:**
```json
{
  "realized_pnl": 5.25,
  "settlement_ts_ms": 1709472300000
}
```

**Response:** `200 OK`
```json
{
  "trade_id": "trade_abc123",
  "realized_pnl": 5.25,
  "settlement_ts_ms": 1709472300000
}
```

**Error codes:**
- `404` — trade_id not found.
- `400` — missing required fields.

### GET /api/execution/metrics

Query execution metrics for a leader.

**Query params:** `leader_address`, `days_lookback` (default 7), `limit` (default 100).

**Response:**
```json
{
  "leader_address": "0x1234...",
  "period_days": 7,
  "total_trades": 42,
  "settled_trades": 38,
  "live_pnl": 125.50,
  "live_sharpe": 1.35,
  "live_win_rate": 0.58,
  "avg_prediction_score": 0.71,
  "recent_prediction_accuracy": 0.62,
  "consecutive_losses": 2
}
```

### GET /api/execution/comparison

Get live-vs-backtest comparison for a leader.

**Query params:** `leader_address`, `days_lookback` (default 7).

**Response:**
```json
{
  "leader_address": "0x1234...",
  "timestamp_ms": 1709472000000,
  "live_pnl": 125.50,
  "backtest_pnl": 315.00,
  "live_sharpe": 1.35,
  "backtest_sharpe": 2.10,
  "live_win_rate": 0.58,
  "backtest_win_rate": 0.62,
  "performance_ratio": 0.40,
  "degradation_severity": "moderate",
  "trades_count": 38
}
```

### GET /api/execution/check-drift

Manually trigger drift detection check for a leader.

**Query params:** `leader_address`.

**Response:**
```json
{
  "leader_address": "0x1234...",
  "timestamp_ms": 1709472000000,
  "performance_alerts": [
    {
      "detector": "LivePerformanceDriftDetector",
      "severity": "critical",
      "message": "Live PnL 125.50 is 40% of backtest baseline"
    }
  ],
  "accuracy_alerts": [
    {
      "detector": "PredictionAccuracyDriftDetector",
      "severity": "warning",
      "message": "Prediction accuracy 45% equals minimum threshold"
    }
  ],
  "retraining_request_created": true,
  "request_id": "req_xyz789"
}
```

**Error codes:**
- `404` — leader_address has insufficient data.
- `422` — unable to compute metrics.

### POST /api/retraining/requests

Approve or reject a pending retraining request.

**Request body:**
```json
{
  "request_id": "req_xyz789",
  "action": "approve",
  "approved_by": "operator@company.com"
}
```
or
```json
{
  "request_id": "req_xyz789",
  "action": "reject",
  "rejection_reason": "Leader not active enough; defer for 1 week"
}
```

**Response:** `200 OK`
```json
{
  "id": "req_xyz789",
  "leader_address": "0x1234...",
  "status": "approved",
  "approved_by": "operator@company.com",
  "approved_at": "2026-03-03T10:15:00Z"
}
```

**Error codes:**
- `404` — request_id not found.
- `400` — invalid action or missing fields.
- `409` — request is not in pending_approval status.

### GET /api/retraining/requests

List pending, approved, or completed retraining requests.

**Query params:** `leader_address` (optional), `status` (optional: pending_approval, approved, rejected, completed).

**Response:**
```json
[
  {
    "id": "req_xyz789",
    "leader_address": "0x1234...",
    "triggered_by": "LivePerformanceDriftDetector",
    "triggered_at": "2026-03-03T09:00:00Z",
    "drift_reason": "Live PnL dropped to 40% of backtest",
    "status": "pending_approval"
  }
]
```

---

## 7. Cross-repo work items

- `[repo: crank-control]` Execution result submission handler — POST to `/api/execution/trades` after fills occur.
- `[repo: crank-control]` Trade settlement handler — PATCH `/api/execution/{trade_id}/settle` on settlement confirmation.
- `[repo: crank-control]` Retraining request dashboard — list pending requests, allow approve/reject with reason.
- `[repo: crank-control]` Live execution metrics display — show live vs. backtest comparison, degradation severity badge.
- `[repo: crank-control]` Prediction accuracy monitoring UI — track per-leader prediction accuracy over time.

Linked PRD (Crank-control): `crank-control/docs/prd/PRD-P0-PHASE-4-execution-feedback-ui-260303.md` — execution drift check and retraining request management UI. **Complete.**
Linked PRD (Crank): `crank/docs/prds/PRD-P0-PHASE-4-execution-result-posting-260303.md` — POST execution results and settlements to Mentat. **Pending.**

---

## 8. Acceptance criteria

| # | Criterion | Pass condition |
|---|-----------|----------------|
| AC-1 | ExecutionDB schema creates cleanly | `ExecutionDB("test.db")` creates all 3 tables without error |
| AC-2 | Full CRUD round-trip | Execution upsert, prediction insert, settlement update, all query methods return correct data |
| AC-3 | Live-vs-backtest comparison computes correctly | LiveVsBacktestComparison.performance_ratio = live_pnl / backtest_pnl; degradation_severity categorizes correctly |
| AC-4 | Performance snapshot builds and stores | `build_performance_snapshot()` creates snapshot with correct metrics; persists to DB; queryable via `get_performance_snapshots()` |
| AC-5 | LivePerformanceDriftDetector fires on threshold breach | Performance ratio < `performance_ratio_critical` produces critical alert; < warning threshold produces warning |
| AC-6 | PredictionAccuracyDriftDetector fires on low accuracy | Prediction accuracy < `min_prediction_accuracy` produces critical alert |
| AC-7 | No false alerts when within thresholds | Both detectors return empty list when performance and accuracy are within bounds |
| AC-8 | RetrainingRequest always pending_approval | `maybe_trigger_retraining()` returns request with status="pending_approval"; never auto-runs training |
| AC-9 | Human gate enforced | Retraining cannot transition from pending_approval to completed without approve action |
| AC-10 | All 6 API endpoints respond correctly | 200/201/404/409/422 per contract; round-trip correctness for all payloads |
| AC-11 | Consecutive loss tracking | ExecutionMetrics includes consecutive_losses count; resets on win |
| AC-12 | Settlement updates propagate | After PATCH settle, prediction accuracy detector sees settled trade; metrics reflect realized PnL |
| AC-13 | 90 tests pass, 0 regressions | All tests in test suite green; existing test suite unaffected |

---

## 9. Risks and open questions

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Crank POST latency delays feedback loop | Low | API accepts async; batching permitted; no strict SLA required in Phase 4 |
| Prediction score interpretation varies by model | Medium | Document prediction score semantics (probability vs. score vs. ranking); standardize in bundled metadata |
| Insufficient settled trades for accuracy computation | Medium | PredictionAccuracyDriftDetector skips if <10 settled trades; log warning |
| Retraining request piles up with no approvals | Low | Operator dashboard alerts on pending requests older than 3 days |
| Performance ratio division by zero (backtest_pnl=0) | Low | Safe division; clamp performance_ratio to [0, inf); log warning when backtest_pnl <= 0 |
| SQLite write contention under trade ingestion | Low | Use WAL mode; assume single ingestion queue per leader |

**Open questions:**
- Should retraining completion require Mentat to mark status="completed", or should Crank do this?
- Should prediction accuracy use directional only (sign match) or magnitude-based (e.g., correlation)?
- Should live-vs-backtest baseline be per-leader or global, and should it be refreshed (e.g., weekly)?

---

## 10. Milestones

| Milestone | Description | Status |
|-----------|-------------|--------|
| PRDM1 | Execution Ingestion & Prediction Tracking: ExecutionDB schema, ExecutionResult/PredictionRecord, compare_live_vs_backtest, build_performance_snapshot, 5 API endpoints | Completed |
| PRDM2 | Drift Detection & Retraining Triggers: MonitorConfig execution thresholds, LivePerformanceDriftDetector, PredictionAccuracyDriftDetector, RetrainingQueue, retraining approval endpoints | Completed |
