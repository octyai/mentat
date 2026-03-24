from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from mentat.api.singletons import _get_vol_forecast_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["forecasting"])


class VolTransitionPredictRequest(BaseModel):
    """Request to predict next regime transition."""

    features: list[float] = Field(..., description="Current feature values")
    feature_names: list[str] | None = Field(None, description="Feature names (for validation)")
    current_regime: int = Field(..., description="Current regime ID")


@router.post("/api/forecasting/vol-transition/predict")
def vol_transition_predict(req: VolTransitionPredictRequest) -> dict[str, Any]:
    """Predict next-regime transition probabilities from current features + regime."""
    svc = _get_vol_forecast_service()
    if not svc.loaded:
        if not svc.load_model():
            raise HTTPException(status_code=503, detail="No vol transition model available. Build a VOL_TRANSITION bundle first.")
    try:
        return svc.predict(req.features, req.current_regime, req.feature_names)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/api/forecasting/vol-transition/calibration")
def vol_transition_calibration() -> dict[str, Any]:
    """Return calibration metrics for the loaded vol transition model."""
    svc = _get_vol_forecast_service()
    if not svc.loaded:
        if not svc.load_model():
            raise HTTPException(status_code=503, detail="No vol transition model available.")
    try:
        return svc.calibration()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/api/forecasting/vol-transition/status")
def vol_transition_status() -> dict[str, Any]:
    """Return vol transition model status (loaded, stale, missing)."""
    svc = _get_vol_forecast_service()
    return svc.status()


@router.post("/api/forecasting/vol-transition/reload")
def vol_transition_reload() -> dict[str, Any]:
    """Force reload the vol transition model from the latest bundle."""
    svc = _get_vol_forecast_service()
    success = svc.load_model()
    if not success:
        raise HTTPException(status_code=503, detail="No vol transition model found to reload.")
    return svc.status()
