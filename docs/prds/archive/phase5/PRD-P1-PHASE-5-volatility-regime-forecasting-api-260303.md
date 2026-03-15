# PRD (P1) — Volatility Regime Forecasting API (Mentat)

**Doc ID:** M-PRD-040
**Priority:** P1
**Phase scope:** Phase 5c
**Status:** In Progress
**Owner:** Mentat
**Component:** `mentat` (vol transition → production API)
**Feeds:** Phase 2 vol transition bundle models → live forecasting API for Crank consumption
**Last updated:** 2026-03-03

---

## 1. Problem statement

Phase 2 built a volatility transition forecast bundle (`src/mentat/backtest/vol_transition.py`) that trains a classifier to predict next-period regime transitions from current features. However, this bundle only runs offline as part of the artifact pipeline — there is no production API endpoint that Crank can call to get real-time transition probability predictions.

Without a live forecasting API:
1. **Crank cannot pre-emptively tighten risk parameters** when a regime transition is imminent.
2. **Crank-Control cannot display forecast cards** or probability timelines on the Regimes page.
3. **The vol transition model sits idle** after training — it produces a bundle artifact but is never served.

---

## 2. Goals

### 2.1 Phase 5c goals (this PRD)

1. **[P0]** `POST /api/forecasting/vol-transition/predict` — accept current features + regime_id, return next-regime transition probabilities using the trained vol transition model.
2. **[P0]** `GET /api/forecasting/vol-transition/calibration` — return calibration metrics (accuracy, Brier score, ECE) for the most recently loaded model.
3. **[P0]** Model loading: load trained vol transition model from artifact bundle on startup or first request; cache in memory with configurable TTL.
4. **[P1]** `GET /api/forecasting/vol-transition/status` — return model status (loaded, stale, missing), last loaded timestamp, and model metadata.
5. **[P1]** `POST /api/forecasting/vol-transition/reload` — force reload model from latest bundle.

### 2.2 Non-goals

- Training new vol transition models via API (training remains in the offline bundle pipeline).
- Multi-model serving (only the most recent vol_transition bundle is served).
- Real-time streaming predictions (request/response is sufficient for Crank's polling interval).
- Ensemble forecasting across multiple estimators (serve the single trained model).

---

## 3. Interfaces / Contracts

### POST /api/forecasting/vol-transition/predict

**Request body:**
```json
{
  "features": [0.12, -0.03, 1500.0, 2000.0, 0.85, 0.02],
  "feature_names": ["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5", "rsi_14", "rv_24h"],
  "current_regime": 1
}
```

**Response:** `200 OK`
```json
{
  "predicted_regime": 2,
  "transition_probabilities": {
    "0": 0.05,
    "1": 0.30,
    "2": 0.65
  },
  "confidence": 0.65,
  "model_name": "vol_transition",
  "model_estimator": "logistic",
  "cached": false
}
```

**Errors:**
- `400` — missing features, wrong feature count, or missing current_regime.
- `503` — no vol transition model loaded (bundle not found).

### GET /api/forecasting/vol-transition/calibration

**Response:** `200 OK`
```json
{
  "accuracy": 0.7234,
  "brier_score": 0.182345,
  "ece": 0.043210,
  "n_predictions": 1500,
  "model_name": "vol_transition",
  "estimator": "logistic",
  "classes": [0, 1, 2],
  "n_train": 1200
}
```

**Errors:**
- `503` — no model loaded.

### GET /api/forecasting/vol-transition/status

**Response:** `200 OK`
```json
{
  "status": "loaded",
  "model_name": "vol_transition",
  "loaded_at": "2026-03-03T10:00:00Z",
  "bundle_path": "/path/to/artifacts/vol_transition",
  "stale": false,
  "ttl_seconds": 3600
}
```

### POST /api/forecasting/vol-transition/reload

**Response:** `200 OK`
```json
{
  "status": "reloaded",
  "model_name": "vol_transition",
  "loaded_at": "2026-03-03T12:00:00Z"
}
```

---

## 4. Module design

### 4.1 New module: `src/mentat/forecasting/vol_transition_service.py`

```python
class VolTransitionService:
    """In-memory cache for a trained vol transition model with prediction API."""

    def __init__(self, artifacts_dir: Path, ttl_seconds: int = 3600):
        ...

    def load_model(self) -> bool:
        """Scan artifacts_dir for latest VOL_TRANSITION bundle, load model + scaler."""

    def predict(self, features: list[float], current_regime: int) -> dict:
        """Return transition probabilities for next regime."""

    def calibration(self) -> dict:
        """Return calibration metrics from the loaded model's metadata."""

    def status(self) -> dict:
        """Return model status, loaded_at, stale flag."""
```

### 4.2 API endpoints in `src/mentat/api/app.py`

Four new routes under `/api/forecasting/vol-transition/`:
- `POST /predict`
- `GET /calibration`
- `GET /status`
- `POST /reload`

### 4.3 Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `MENTAT_VOL_FORECAST_TTL` | `3600` | Cache TTL in seconds before auto-reload |
| `MENTAT_ARTIFACTS_DIR` | `artifacts` | Directory to scan for vol_transition bundles |

---

## 5. Cross-repo work items

- `[repo: crank]` Consume `POST /api/forecasting/vol-transition/predict` to pre-emptively tighten risk parameters when transition probability > threshold.
- `[repo: crank-control]` Forecast cards and probability timeline on Regimes page (M7).

Linked PRD (Crank): `crank/docs/prds/PRD-P1-PHASE-5-volatility-forecasting-consumption-260303.md` — **To be created.**

---

## 6. Acceptance criteria

| # | Criterion | Pass condition |
|---|-----------|----------------|
| AC-1 | Predict endpoint returns valid probabilities | Sum of transition_probabilities ≈ 1.0; predicted_regime matches argmax |
| AC-2 | Calibration endpoint returns stored metrics | accuracy, brier_score, ece match bundle metadata |
| AC-3 | Model loads from bundle on first request | Service auto-loads latest VOL_TRANSITION bundle from artifacts dir |
| AC-4 | 503 when no model available | Both predict and calibration return 503 when no bundle exists |
| AC-5 | Feature validation | 400 when feature count doesn't match model expectation |
| AC-6 | All new tests pass, 0 regressions | New tests + full suite green |

---

## 7. Risks and open questions

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| No trained bundle on disk at startup | Medium | Return 503 with clear message; log warning |
| Feature name mismatch between caller and model | Low | Validate feature_names against model's expected names |
| Model staleness (trained on old data) | Medium | TTL-based reload + manual reload endpoint; stale flag in status |

---

## 8. Milestones

| Milestone | Description | Status |
|-----------|-------------|--------|
| PRDM1 | Vol transition service + API endpoints + tests | In Progress |
