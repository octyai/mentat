# Mentat future outlook

This document summarizes additional features planned for Mentat. The **canonical checklist** is in [ROADMAP.md](../ROADMAP.md) under **Future (Mentat) v2 / Backlog** (all complete). Optional follow-ups are listed under **Next steps (optional)** (all done). **Phase 2 prep (Mentat)** summarizes Mentat-side readiness for Crank integration. All items stay within the research-app scope and keep the Crank artifact contract (ONNX, feature config, short doc) unchanged.

---

## Summary by area

| Area | Focus | Crank impact |
|------|--------|--------------|
| **Data and ingestion** | Multi-symbol runs, incremental load, data manifest, compression options | Same schema; manifest helps parity |
| **Feature engineering** | Windowed features, feature importance, pluggable modules, drift stats export | FeaturePipe must mirror; stats for drift |
| **Training and validation** | Hyperparameter search, more model types, cross-validation reporting, calibration | Same ONNX/config contract |
| **Backtesting** | Position sizing, multi-symbol backtest, equity curve export, stress scenarios | Same BacktestResult |
| **Export and artifacts** | Model versioning/registry, bundle artifact, ONNX validation, short-doc extensions | Optional fields only |
| **APIs** | Backtest API, ML service API, health/version endpoint (for Crank Control) | No contract change |
| **Developer experience** | Notebooks, CLI extras, CI parity, structured logging | None |

---

## Prioritization guidance

- **High value, low dependency:** Hyperparameter search, equity curve export, CLI `run-backtest-only` and `list-models`, notebooks.
- **Enables Crank Control:** Backtest API, ML service API, model registry, health/version endpoint — implement when Crank Control is ready.
- **Requires Crank alignment:** Windowed features (Crank FeaturePipe must support same buffer semantics); feature drift stats (Crank or Crank Control consumes them).

New artifact fields (e.g. `feature_stats.json`, bundle manifest) should remain **optional** and documented in [DATA_CONTRACTS.md](DATA_CONTRACTS.md) or a dedicated artifact spec.

---

## See also

- [ROADMAP.md](../ROADMAP.md) — Phase 1, 1.5, Future (done), and **Future (Mentat) v2 / Backlog** (checklist).
- [CRANK_INTEGRATION.md](CRANK_INTEGRATION.md) — Data contracts and how to produce artifacts for Crank.
- [DATA_CONTRACTS.md](DATA_CONTRACTS.md) — Snapshot schema, feature vector, model contract.
