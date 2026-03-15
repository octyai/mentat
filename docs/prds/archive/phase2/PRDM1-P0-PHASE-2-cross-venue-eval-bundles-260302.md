# PRDM1 — Cross-Venue Evaluation Bundles

**PRD:** `PRD-P0-PHASE-2-cross-venue-eval-bundles-260228.md`
**Status:** Complete
**Last updated:** 2026-03-02

---

## Tasks

- [x] T1: `VenueConfig` dataclass — name, taker_fee_bps, maker_fee_bps, latency_ms
- [x] T2: `evaluate_venue()` — single-venue PnL/Sharpe/hit-rate with fee overlay and staleness
- [x] T3: `staleness_sensitivity()` — sweep staleness 0..max and measure degradation
- [x] T4: `build_cross_venue_bundle()` — orchestrate eval → BundleWriter → validate
- [x] T5: Register `BundleType.CROSS_VENUE` in artifact_schema + bundle_validator
- [x] T6: CLI `run-cross-venue` subcommand (JSON inputs for predictions, prices, venues)
- [x] T7: Tests — venue eval, staleness sweep, bundle files, validation, metrics JSON, report sections

---

## Checklist

- [ ] dataset contract changes: N/A (consumes predictions + prices)
- [ ] feature contract changes: N/A
- [x] training + evaluation outputs: per-venue metrics + staleness sensitivity in xvenue_metrics.json
- [x] export + ingestion validation: `validate_bundle()` passes for cross_venue type
- [x] parity test pass/fail: 8 tests, all pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/backtest/cross_venue.py` | Venue evaluation, staleness sensitivity, bundle builder |
| `tests/test_cross_venue_bundle.py` | 8 tests |
| `src/mentat/cli.py` | `run-cross-venue` subcommand |

---

## Bundle contents

| File | Format | Description |
|------|--------|-------------|
| `bundle.json` | JSON | Standard bundle metadata |
| `report.md` | Markdown | Venue comparison table + staleness sensitivity tables |
| `xvenue_metrics.json` | JSON | venues array (per-venue metrics), staleness_sensitivity map, config |
