# PRDM1 — Governance UI Pages: Audit Log, Lineage DAG, Model Cards

**PRD:** `PRD-P1-PHASE-8-crank-control-governance-pages-260304.md`
**Status:** Planned
**Last updated:** 2026-03-04

> PRDM1 covers three Crank-Control governance pages: audit log viewer, lineage DAG visualization, and model card browser.

---

## Milestone Goal

Implement three governance UI pages in Crank-Control consuming Mentat's governance API endpoints.

---

## Tasks

- [ ] T1: Audit log page (`/governance/audit-log`) — filterable table with entity_id, event_type, date range filters, pagination
- [ ] T2: Audit log row expansion — click to expand full details JSON, correlation ID cross-linking
- [ ] T3: Lineage DAG page (`/governance/lineage`) — model selector, interactive DAG graph (React Flow or D3.js)
- [ ] T4: Lineage node detail — click node for model_id, created_at, dataset_hash, config_hash; champion highlighting
- [ ] T5: Model card browser (`/governance/model-cards`) — card grid/list view with search, model_id, description, metrics, created_at
- [ ] T6: Model card detail view — full card with metrics table, feature list, training data, links to lineage and promotion history
- [ ] T7: Empty states — "No lineage recorded", "No model cards", "No audit entries" messages
- [ ] T8: Tests — component tests for each page, API mock tests

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A (UI pages only)
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: Component tests for all 3 pages

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank-control] app/governance/audit-log/page.tsx` | Audit log viewer |
| `[crank-control] app/governance/lineage/page.tsx` | Lineage DAG visualization |
| `[crank-control] app/governance/model-cards/page.tsx` | Model card browser |
| `[crank-control] tests/governance/` | Component tests |
