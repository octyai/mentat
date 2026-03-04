# PRD — Quantitative Analysis Tools (Crank-Control)

**Doc ID:** M-PRD-073
**Priority:** P1
**Phase scope:** Phase 8 — Track E
**Status:** Complete
**Owner:** Crank-Control (spec authored by Mentat)
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Three quantitative analysis tool pages for Crank-Control: Kelly sizing calculator, tail risk analyzer, and execution algorithm comparison. These consume Mentat's Phase 6 quantitative APIs.

---

## Context

Phase 6 added three quantitative analytics modules:
- Kelly criterion (M-PRD-052): `POST /api/kelly/sizing`, `POST /api/kelly/ruin`
- Tail risk / CVaR (M-PRD-053): `POST /api/tail-risk/analyze`, `POST /api/tail-risk/cvar`, `POST /api/tail-risk/stress-test`
- Execution algorithms (M-PRD-055): `POST /api/exec-algos/compare`, `POST /api/exec-algos/simulate`, `POST /api/exec-algos/optimal-split`

These are powerful analytical tools that need user-friendly interfaces in Crank-Control.

---

## Requirements

### Page 1: Kelly Sizing Calculator (`/tools/kelly`)

1. **Data sources:**
   - `POST /api/kelly/sizing` — basic Kelly calculation
   - `POST /api/kelly/ruin` — Kelly with ruin probability
2. **UI elements:**
   - Input form: win probability, win/loss ratio, bankroll, max fraction
   - Results display: Kelly fraction, half-Kelly, quarter-Kelly, expected growth rate
   - Ruin analysis toggle: add ruin probability constraint
   - Interactive slider: adjust win probability and see Kelly fraction update in real-time
   - Chart: Kelly fraction vs win probability curve
   - Sizing table: recommended position sizes for different risk levels

### Page 2: Tail Risk Analyzer (`/tools/tail-risk`)

1. **Data sources:**
   - `POST /api/tail-risk/analyze` — comprehensive analysis
   - `POST /api/tail-risk/cvar` — CVaR calculation
   - `POST /api/tail-risk/stress-test` — stress scenarios
2. **UI elements:**
   - Input: returns data (paste, upload CSV, or select model's live returns)
   - Results dashboard:
     - CVaR at 95%/99% confidence levels
     - VaR vs CVaR comparison bar chart
     - Return distribution histogram with VaR/CVaR lines marked
     - Stress test scenarios table with worst-case losses
   - Export: results as JSON/PDF

### Page 3: Execution Algorithm Comparison (`/tools/exec-algos`)

1. **Data sources:**
   - `POST /api/exec-algos/compare` — compare TWAP/VWAP/optimal-split
   - `POST /api/exec-algos/simulate` — simulate single algorithm
   - `POST /api/exec-algos/optimal-split` — optimal splitting detail
2. **UI elements:**
   - Input form: total order size, Kyle's lambda, number of slices, volume profile
   - Comparison table: TWAP vs VWAP vs Optimal Split (fill %, VWAP deviation, impact bps, cost)
   - Bar chart: impact comparison across algorithms
   - Optimal split detail: slice sizes chart, impact savings gauge
   - Winner recommendation with explanation

---

## Non-goals

- No live trading integration from these pages (analysis only).
- No custom algorithm implementation.
- No historical execution analysis (use execution metrics page for that).

---

## Interfaces / Contracts

### POST /api/kelly/sizing
Request: `{ win_probability, win_loss_ratio, bankroll, max_fraction }`
Response: `{ kelly_fraction, half_kelly, expected_growth_rate, ... }`

### POST /api/tail-risk/analyze
Request: `{ returns: [...], confidence_level }`
Response: `{ var_95, cvar_95, expected_shortfall, distribution_stats, ... }`

### POST /api/exec-algos/compare
Request: `{ total_size, kyle_lambda, n_slices, volume_profile: [...] }`
Response: `{ algorithms: [{ name, fill_pct, vwap_deviation_bps, total_impact_bps, ... }] }`

---

## Acceptance Criteria

- Kelly calculator shows fraction, half-Kelly, ruin analysis
- Tail risk page shows CVaR, distribution histogram, stress test results
- Exec algo comparison shows side-by-side with winner recommendation
- All pages handle empty/error states
- Interactive elements (sliders, toggles) update results dynamically
- Export functionality works

---

## Risks

| Risk | Mitigation |
|------|------------|
| Users misinterpret Kelly sizing as trading advice | Add disclaimer; show half-Kelly as default |
| Large return series slow tail risk computation | Limit input to 10,000 points; show progress |
| Volume profile data hard to obtain | Provide example/default profile |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Implement 3 quantitative tool pages
- `[repo: mentat]` Quantitative APIs stable from Phase 6 (M-PRD-052, 053, 055)
