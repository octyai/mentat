# PRD: Cross-Repo Streaming & Governance Contracts (Phase 7)

**ID:** M-PRD-065
**Priority:** P2
**Track:** E — Cross-Repo Debt
**Date:** 2026-03-04
**Status:** Partial (archived 2026-03-15)

---

## 1. SSE Contract for Crank-Control

### Endpoint
```
GET /api/events/stream?types=<comma-separated>&since_id=<event_id>
```

### EventType Values (15)
| EventType | Dotted Value |
|-----------|-------------|
| TRADE_INGESTED | `trade.ingested` |
| TRADE_SETTLED | `trade.settled` |
| DRIFT_ALERT | `drift.alert` |
| RETRAIN_REQUESTED | `retrain.requested` |
| RETRAIN_APPROVED | `retrain.approved` |
| RETRAIN_STAGE_CHANGED | `retrain.stage_changed` |
| RETRAIN_COMPLETED | `retrain.completed` |
| RETRAIN_FAILED | `retrain.failed` |
| PROMOTION_DECIDED | `promotion.decided` |
| PROMOTION_ROLLED_BACK | `promotion.rolled_back` |
| AB_TEST_COMPLETED | `ab_test.completed` |
| SCHEDULER_JOB_COMPLETED | `scheduler.job_completed` |
| SCHEDULER_JOB_FAILED | `scheduler.job_failed` |
| SNAPSHOT_AGGREGATED | `snapshot.aggregated` |
| MODEL_EXPORTED | `model.exported` |

### SSE Format
```
id:<event_id>
event:<event_type_value>
data:<json_payload>

```

### Reconnection Protocol
1. Client stores last received `id:` value
2. On disconnect, reconnect with `?since_id=<last_id>`
3. Server replays missed events from ring buffer (max 5000)
4. Keepalive comment (`:keepalive\n\n`) every 30 seconds

### Supporting Endpoints
- `GET /api/events/history?types=&limit=50` — JSON array of recent events
- `GET /api/events/types` — list all EventType values

---

## 2. Governance API Contract for Crank-Control

### Endpoints
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/governance/audit-log` | Query immutable audit log (filters: entity_id, event_type, since, limit) |
| GET | `/api/governance/lineage/{model_id}` | Get lineage chain for a model |
| GET | `/api/governance/lineage/{model_id}/graph` | Get DAG (root, nodes, edges) |
| GET | `/api/governance/model-cards` | List all model cards |
| GET | `/api/governance/model-cards/{model_id}` | Get single model card |
| POST | `/api/governance/model-cards/{model_id}` | Create/update model card |
| GET | `/api/governance/promotion-decisions` | List promotion decisions |
| GET | `/api/governance/promotion-decisions/{decision_id}` | Get single decision |

### Suggested Crank-Control UI Pages
1. **Audit Log Viewer** — Filterable table of audit_log entries with correlation ID links
2. **Lineage Visualization** — DAG graph of model lineage (use `/lineage/{model_id}/graph`)
3. **Model Card Browser** — List + detail pages for auto-generated model cards

---

## 3. SSE Subscription for Crank

### `mentat_client.rs` Additions

**Promotion Hot-Swap:**
- Subscribe to `promotion.decided` events via SSE
- On `action: "promoted"` with `auto_promoted: true`, hot-swap model ONNX artifact
- Verify new model hash matches `feature_config.json` contract before activation

**Drift Alert Gating:**
- Subscribe to `drift.alert` events via SSE
- On `severity: "critical"`, disable trading for the affected model_id
- On `severity: "warning"`, reduce position size (optional gating policy)

---

## 4. Carried Forward from Phase 6

### Crank Items (5)
- [ ] Kelly criterion wiring — consume `kelly_fraction` from Mentat `/api/kelly/sizing`
- [ ] CVaR gating — consume tail risk from `/api/tail-risk/cvar` for position limits
- [ ] Execution algorithm selection — consume optimal split from `/api/exec-algos/optimal-split`
- [ ] Promotion hot-swap — react to SSE `promotion.decided` (described above)
- [ ] Retraining proxy — trigger `/api/retraining/requests` when Crank detects local drift

### Crank-Control UI Pages (7)
- [ ] Execution metrics dashboard — `/api/execution/metrics/{model_id}`
- [ ] Retraining request management — `/api/retraining/requests` + approve/reject
- [ ] Promotion decision history — `/api/promotion/history`
- [ ] Strategy drift visualization — `/api/strategy-drift/check`
- [ ] Kelly sizing calculator — `/api/kelly/sizing`
- [ ] Tail risk analyzer — `/api/tail-risk/analyze`
- [ ] Execution algorithm comparison — `/api/exec-algos/compare`

---

## Cross-References
- **Mentat M-PRD-056:** Event Bus → provides SSE source
- **Mentat M-PRD-057:** SSE Endpoint → implements streaming contract
- **Mentat M-PRD-059–061:** Governance DB/Service/API → provides governance endpoints
- **Crank:** Requires `mentat_client.rs` SSE subscription module
- **Crank-Control:** Requires 3 new UI pages (audit, lineage, model cards) + 7 carried forward
