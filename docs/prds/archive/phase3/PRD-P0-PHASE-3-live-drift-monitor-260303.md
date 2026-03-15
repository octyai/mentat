# PRD (P0) — Live Drift Monitor & Re-Analysis Triggers (Mentat)

**Doc ID:** M-PRD-031
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Owner:** Mentat
**Component:** `mentat` (polymarket / monitoring)
**Feeds:** Phase 2 leader analysis outputs (edge_summary, ClassificationResult, LeaderQualityScore), Crank-control alert feed
**Last updated:** 2026-03-03

---

## 1. Problem statement

Phase 2 leader analysis is **point-in-time**: an operator clicks "Analyze" and receives a one-shot report. Once generated, that report is static. Leader behavior is not static — strategies decay, regimes shift, edges erode, and leaders go inactive. The system currently provides no way to:

1. **Detect when a leader's behavior has changed** since the last analysis.
2. **Alert operators** when a leader's quality, edge, or classification has degraded beyond a configured threshold.
3. **Trigger re-analysis automatically** when drift is detected, reducing operator toil.

Without a monitoring loop, Crank may continue copying a leader whose edge has eroded to zero or whose strategy family has shifted to one that is no longer favorable — silently degrading PnL.

---

## 2. Goals

### 2.1 Phase 3a goals (this PRD)

1. **[P0]** SQLite-backed persistence layer (`MonitorDB`) for per-leader monitoring state: historical quality scores, last analysis timestamps, alert records, and monitor configuration.
2. **[P0]** `Alert` and `MonitorConfig` dataclasses representing alert records and per-leader threshold configuration.
3. **[P0]** Four drift detectors:
   - **EdgeDecayDetector** — tracks realized edge over rolling windows (24h, 7d, 30d); fires when edge survival drops below configured threshold.
   - **ClassificationDriftDetector** — re-runs classification features on the leader's latest trades; fires when primary strategy family changes or confidence drops below threshold.
   - **QualityTrendDetector** — computes delta and trend over persisted quality score history; fires when cumulative drop exceeds `rebalance_quality_drop_threshold`.
   - **InactivityDetector** — fires when a leader has had no new trades for more than `inactivity_hours` hours.
4. **[P0]** Configurable thresholds per leader via `MonitorConfig`.
5. **[P0]** Orchestrator function `run_monitor_check(leader_address, db, config)` that runs all four detectors and persists resulting alerts.
6. **[P0]** Alert system with two trigger modes: `alert_only` (emit alert, do not re-trigger analysis) and `auto_reanalyze` (POST `/api/polymarket/analyze` when trigger fires).
7. **[P0]** Four API endpoints: list monitors, configure a monitor, list alerts, manual check trigger.

### 2.2 Non-goals

- Real-time streaming event ingestion (monitors run on a polling schedule or manual trigger).
- External database or message broker (SQLite stdlib only, no Redis, Kafka, or Postgres).
- Automated capital reallocation in response to alerts (Crank reads alerts, human approves action).
- Monitoring of non-Polymarket venues (Phase 3b scope, pending Kalshi adapter).
- Historical backfill of alert states before the monitor was configured.

---

## 3. Data requirements

### 3.1 Inputs (from Phase 2 analysis bundles)

- `edge_summary` per leader (from `edge.py`) — per-trade edge timeseries for decay computation.
- `ClassificationResult` per leader (from `classifier.py`) — strategy family and confidence.
- `LeaderQualityScore` per leader (from `leader_quality.py`) — composite score history.
- Leader trade timestamps — for inactivity detection.

### 3.2 Persistence (MonitorDB — SQLite)

Tables:
- `quality_snapshots(leader_address, score, analysis_ts)` — time series of quality scores.
- `alerts(id, leader_address, detector, severity, message, fired_at, acknowledged)` — alert records.
- `monitor_configs(leader_address, config_json, updated_at)` — per-leader `MonitorConfig`.
- `last_check(leader_address, checked_at, last_trade_ts)` — last monitor run metadata.

---

## 4. Module design

### 4.1 Locations

- `src/mentat/polymarket/monitor_db.py` — `MonitorDB` class with full CRUD.
- `src/mentat/polymarket/monitor.py` — detectors, `MonitorConfig`, `Alert`, orchestrator.

### 4.2 Dataclasses

```python
@dataclass
class MonitorConfig:
    leader_address: str
    mode: Literal["alert_only", "auto_reanalyze"] = "alert_only"
    edge_decay_threshold: float = 0.5        # fraction of original edge remaining
    edge_window_hours: int = 24              # rolling window for edge decay check
    classification_confidence_threshold: float = 0.60
    quality_drop_threshold: float = 15.0    # cumulative drop since last analysis
    inactivity_hours: int = 48              # hours without new trades = inactive
    enabled: bool = True

@dataclass
class Alert:
    id: str                                  # uuid4
    leader_address: str
    detector: str                            # "edge_decay" | "classification_drift" | "quality_trend" | "inactivity"
    severity: Literal["warning", "critical"]
    message: str
    fired_at: str                            # ISO 8601
    acknowledged: bool = False
```

### 4.3 MonitorDB methods

| Method | Description |
|--------|-------------|
| `__init__(db_path)` | Open/create SQLite DB; run schema migrations |
| `upsert_config(config)` | Insert or replace MonitorConfig |
| `get_config(leader_address)` | Return MonitorConfig or None |
| `list_configs()` | Return all active MonitorConfig records |
| `record_quality_snapshot(leader_address, score, ts)` | Insert quality snapshot row |
| `get_quality_history(leader_address, limit)` | Return list of (score, ts) tuples |
| `insert_alert(alert)` | Persist Alert record |
| `get_alerts(leader_address, since_ts, acknowledged)` | Query alerts with filters |
| `acknowledge_alert(alert_id)` | Set acknowledged=True |
| `update_last_check(leader_address, checked_at, last_trade_ts)` | Upsert last_check row |
| `get_last_check(leader_address)` | Return (checked_at, last_trade_ts) or None |

### 4.4 Detector classes

```python
class EdgeDecayDetector:
    def check(self, leader_address, edge_timeseries, config, db) -> list[Alert]

class ClassificationDriftDetector:
    def check(self, leader_address, current_trades_df, last_classification, config, db) -> list[Alert]

class QualityTrendDetector:
    def check(self, leader_address, current_score, config, db) -> list[Alert]

class InactivityDetector:
    def check(self, leader_address, latest_trade_ts, config, db) -> list[Alert]
```

### 4.5 Orchestrator

```python
def run_monitor_check(
    leader_address: str,
    db: MonitorDB,
    edge_timeseries: pd.Series,
    current_trades_df: pd.DataFrame,
    current_quality_score: float,
    latest_trade_ts: str,
    last_classification: ClassificationResult,
) -> list[Alert]
```

Runs all four detectors sequentially. Persists all resulting alerts via `db.insert_alert()`. Updates `last_check`. If `MonitorConfig.mode == "auto_reanalyze"` and at least one alert fired, POSTs to `/api/polymarket/analyze` internally.

---

## 5. Drift detector logic

### EdgeDecayDetector

```
baseline_edge  = mean edge from last full analysis
recent_edge    = mean edge over trades in last edge_window_hours
survival_ratio = recent_edge / baseline_edge  (clamp to [0, 1])

if survival_ratio < edge_decay_threshold:
    fire "warning" if survival_ratio > 0.25
    fire "critical" if survival_ratio <= 0.25
```

### ClassificationDriftDetector

```
Recompute compute_leader_features() on trades since last analysis.
Rerun classify_leader() on new features.
if new_family != last_family:
    fire "critical" alert
elif new_confidence < classification_confidence_threshold:
    fire "warning" alert
```

### QualityTrendDetector

```
last_score = get_quality_history(leader_address, limit=1)[0].score
delta      = last_score - current_score
if delta > quality_drop_threshold:
    fire "warning" if delta <= 30
    fire "critical" if delta > 30
```

### InactivityDetector

```
hours_since_last_trade = (now - latest_trade_ts).total_seconds() / 3600
if hours_since_last_trade > config.inactivity_hours:
    fire "warning" alert
```

---

## 6. API contract

### GET /api/polymarket/monitors

Returns list of all configured monitors and their last-check status.

**Response:**
```json
[
  {
    "leader_address": "0xabc...",
    "mode": "alert_only",
    "enabled": true,
    "last_check": "2026-03-03T08:00:00Z",
    "open_alerts": 2
  }
]
```

### POST /api/polymarket/monitors/{address}/configure

Create or update a MonitorConfig for a leader.

**Request body:** MonitorConfig fields (all optional except `leader_address`).

**Response:** `200` with the stored MonitorConfig.

**Error codes:**
- `404` — leader address has no completed Phase 2 analysis bundle.
- `400` — invalid threshold values.

### GET /api/polymarket/alerts

Query alerts with optional filters.

**Query params:** `leader_address`, `since` (ISO 8601), `acknowledged` (bool), `severity`.

**Response:**
```json
[
  {
    "id": "uuid4",
    "leader_address": "0xabc...",
    "detector": "edge_decay",
    "severity": "warning",
    "message": "Edge survival 0.38 below threshold 0.50 over 24h window",
    "fired_at": "2026-03-03T07:30:00Z",
    "acknowledged": false
  }
]
```

### POST /api/polymarket/monitors/{address}/check

Manually trigger a monitor check for a specific leader.

**Request body:** None (uses stored MonitorConfig).

**Response:**
```json
{
  "alerts_fired": 1,
  "alerts": [...],
  "auto_reanalyze_triggered": false
}
```

**Error codes:**
- `404` — leader has no MonitorConfig.
- `422` — leader has no completed analysis to compare against.

---

## 7. Cross-repo work items

- `[repo: crank-control]` Alert feed on leader detail page — surface open alerts from `GET /api/polymarket/alerts?leader_address=X`.
- `[repo: crank-control]` Monitor status indicator on leader list — show enabled/disabled badge and open alert count.
- `[repo: crank-control]` Configure thresholds UI in leader settings — POST to `monitors/{address}/configure`.
- `[repo: crank]` Operational alert integration — pause or flag leaders whose quality or edge alert is `critical` severity.

Linked PRD (Crank-control): `crank-control/docs/prd/PRD-P0-PHASE-3-drift-monitor-ui-260303.md` — UI for drift alerts on leader pages. **Complete.**

---

## 8. Acceptance criteria

| # | Criterion | Pass condition |
|---|-----------|----------------|
| AC-1 | MonitorDB schema creates cleanly | `MonitorDB("test.db")` creates all 4 tables without error |
| AC-2 | Full CRUD round-trip | Config upsert, quality snapshot insert, alert insert, all query methods return correct data |
| AC-3 | EdgeDecayDetector fires correctly | Synthetic edge series with survival < threshold produces warning or critical alert |
| AC-4 | ClassificationDriftDetector fires on family change | New classification family != previous family produces critical alert |
| AC-5 | QualityTrendDetector fires on threshold drop | Score drop > `quality_drop_threshold` produces warning; > 30 produces critical |
| AC-6 | InactivityDetector fires when inactive | Hours since last trade > `inactivity_hours` produces warning |
| AC-7 | No false alerts when below threshold | All detectors return empty list when conditions are within bounds |
| AC-8 | Orchestrator persists alerts | Alerts from `run_monitor_check` are queryable via `db.get_alerts()` after the call |
| AC-9 | auto_reanalyze mode triggers POST | When mode is `auto_reanalyze` and alerts fire, internal analyze POST is attempted |
| AC-10 | All 4 API endpoints respond correctly | 200/404/422 per contract; MonitorConfig round-trips through API correctly |
| AC-11 | 27 tests pass, 0 regressions | All tests in `tests/test_monitor.py` green; existing test suite unaffected |

---

## 9. Risks and open questions

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| SQLite write contention under concurrent API requests | Low | Use WAL mode (`PRAGMA journal_mode=WAL`); single-writer assumption acceptable for initial scope |
| Edge timeseries not available at check time | Medium | EdgeDecayDetector skips (no alert) and logs warning when edge data is unavailable |
| Classification re-run requires full feature recompute | Medium | Cache intermediate features in MonitorDB or accept the compute cost for now |
| auto_reanalyze creates analysis loop if edge stays decayed | Low | Add cooldown: re-analysis not triggered again for `min_reanalyze_interval_hours` (default 24) |
| False positives from short edge windows | Medium | Require minimum N trades in window before EdgeDecayDetector fires |

**Open questions:**
- Should alerts have an explicit TTL/expiry, or remain open until acknowledged?
- Should `run_monitor_check` be exposed as a background scheduler task (APScheduler / cron) in Phase 3a, or remain trigger-only?

---

## 10. Milestones

| Milestone | Description | Status |
|-----------|-------------|--------|
| PRDM1 | Storage & Core Detectors: MonitorDB full CRUD, Alert/MonitorConfig dataclasses, EdgeDecayDetector, ClassificationDriftDetector | In Progress |
| PRDM2 | Remaining Detectors & Orchestrator: QualityTrendDetector, InactivityDetector, run_monitor_check | In Progress |
| PRDM3 | API Integration: 4 API endpoints + discovery update | In Progress |
