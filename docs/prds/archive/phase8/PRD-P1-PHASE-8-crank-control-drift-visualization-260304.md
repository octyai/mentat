# PRD — Strategy Drift Visualization (Crank-Control)

**Doc ID:** M-PRD-072
**Priority:** P1
**Phase scope:** Phase 8 — Track D
**Status:** Complete
**Owner:** Crank-Control (spec authored by Mentat)
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Interactive strategy drift visualization page for Crank-Control, consuming Mentat's `POST /api/strategy-drift/check` endpoint (Phase 6, M-PRD-054). Display Sharpe decay chart, signal aging IC, regime mismatch indicator, and composite drift score gauge.

---

## Context

Phase 6 (M-PRD-054) implemented strategy drift detection with four components: Sharpe CUSUM change detection, IC (Information Coefficient) decay measurement, regime mismatch scoring, and a composite drift score. The API endpoint `POST /api/strategy-drift/check` returns all four metrics. Crank-Control needs a dedicated page to visualize these metrics interactively.

---

## Requirements

### Page: Strategy Drift Check (`/strategy-drift`)

1. **Data source:** `POST /api/strategy-drift/check`
2. **Input form:**
   - Returns array input (paste or upload CSV)
   - Predictions array input (paste or upload CSV)
   - Optional: regime labels, lookback window
   - "Run Check" button
3. **Visualization components:**

   **a. Sharpe Decay Chart**
   - Line chart showing rolling Sharpe ratio over time
   - CUSUM change-point markers (vertical lines at detected regime shifts)
   - Reference line at Sharpe = 0
   - Color zones: green (healthy), yellow (warning), red (critical)

   **b. Signal Aging IC**
   - Line chart showing rolling IC (correlation between predictions and returns)
   - Trend line overlay showing IC decay direction
   - Lag analysis: IC at different prediction horizons

   **c. Regime Mismatch Indicator**
   - Gauge/dial showing current regime mismatch score (0–1)
   - Current regime label vs training regime distribution
   - Historical regime transitions timeline

   **d. Composite Score Gauge**
   - Circular gauge showing composite drift score (0–100)
   - Color coding: 0-30 green (stable), 30-60 yellow (drift detected), 60-100 red (action needed)
   - Breakdown: weighted contributions from each component
   - Recommendation text: "Monitor", "Investigate", "Retrain recommended"

4. **Actions:**
   - "Request Retraining" button (calls `POST /api/retraining/requests`) when drift is critical
   - Export results as JSON/CSV

---

## Non-goals

- No live/streaming drift monitoring (batch check only).
- No automatic retraining trigger (requires manual approval via retraining page).
- No strategy comparison (single strategy at a time).

---

## Interfaces / Contracts

### POST /api/strategy-drift/check (Mentat)

**Request:**
```json
{
  "returns": [0.01, -0.02, 0.03, ...],
  "predictions": [0.6, 0.4, 0.7, ...],
  "regime_labels": ["bull", "bear", ...],
  "lookback_window": 60
}
```

**Response:**
```json
{
  "composite_score": 72.5,
  "sharpe_cusum": { "current_sharpe": 0.8, "change_detected": true, "cusum_value": 4.2 },
  "ic_decay": { "current_ic": 0.15, "ic_trend": -0.02, "half_life_periods": 45 },
  "regime_mismatch": { "score": 0.65, "current_regime": "bear", "training_regime": "bull" },
  "recommendation": "retrain_recommended"
}
```

---

## Acceptance Criteria

- Drift check page accepts return/prediction data and calls API
- All 4 visualization components render correctly
- Composite score gauge shows color-coded severity
- "Request Retraining" button creates a retraining request
- Export works for JSON/CSV
- Page handles API errors gracefully

---

## Risks

| Risk | Mitigation |
|------|------------|
| Large datasets slow chart rendering | Client-side downsampling; limit input size |
| Drift interpretation requires domain knowledge | Add tooltip explanations for each metric |
| API computation time for large datasets | Show loading spinner; timeout at 30s |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Implement drift visualization page
- `[repo: mentat]` Strategy drift API stable from Phase 6 (M-PRD-054)
