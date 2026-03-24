from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(tags=["microstructure"])


class KyleLambdaRequest(BaseModel):
    """Request to estimate Kyle's lambda from order flow data."""

    prices: list[float] = Field(..., description="Array of mid-prices or trade prices")
    volumes: list[float] = Field(..., description="Array of trade volumes (unsigned)")
    sides: list[float] | None = Field(None, description="Trade signs (+1 buy, -1 sell). Inferred via tick rule if omitted.")
    min_observations: int = Field(30, ge=10, description="Minimum observations for valid estimation")


@router.post("/api/microstructure/kyle-lambda")
def estimate_kyle_lambda_endpoint(req: KyleLambdaRequest) -> dict[str, Any]:
    """Estimate Kyle's lambda (price impact coefficient) from order flow data."""
    import numpy as np
    from mentat.microstructure.kyle_lambda import estimate_kyle_lambda

    try:
        result = estimate_kyle_lambda(
            np.array(req.prices),
            np.array(req.volumes),
            np.array(req.sides) if req.sides else None,
            min_observations=req.min_observations,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "lambda_estimate": result.lambda_estimate,
        "r_squared": result.r_squared,
        "t_statistic": result.t_statistic,
        "n_observations": result.n_observations,
        "intercept": result.intercept,
        "std_error": result.std_error,
    }


class LiquidityScoreRequest(BaseModel):
    """Request to compute a composite liquidity score."""

    spread_ticks: float = Field(..., description="Current bid-ask spread in ticks (cents)")
    bid_depth_5: float = Field(..., description="Total bid depth at top 5 levels")
    ask_depth_5: float = Field(..., description="Total ask depth at top 5 levels")
    spread_benchmark_ticks: float = Field(2.0, description="Benchmark spread for scoring in ticks")
    depth_benchmark: float = Field(10000.0, description="Benchmark depth for scoring")


@router.post("/api/microstructure/liquidity-score")
def compute_liquidity_score_endpoint(req: LiquidityScoreRequest) -> dict[str, Any]:
    """Compute a composite liquidity score (0-100) from market conditions."""
    from mentat.microstructure.liquidity import compute_liquidity_score

    result = compute_liquidity_score(
        req.spread_ticks,
        req.bid_depth_5,
        req.ask_depth_5,
        spread_benchmark_ticks=req.spread_benchmark_ticks,
        depth_benchmark=req.depth_benchmark,
    )

    return {
        "score": result.score,
        "grade": result.grade,
        "spread_component": result.spread_component,
        "depth_component": result.depth_component,
        "imbalance_component": result.imbalance_component,
        "resilience_component": result.resilience_component,
    }


class SlippagePredictRequest(BaseModel):
    """Request to predict slippage for a trade."""

    order_size: float = Field(..., description="Size of the order")
    spread_ticks: float = Field(..., description="Current bid-ask spread in ticks (cents)")
    depth: float = Field(..., description="Current market depth")
    volatility: float = Field(..., description="Current realized volatility")
    model_coefficients: dict[str, float] = Field(..., description="Calibrated model coefficients")
    model_mae_ticks: float = Field(0.5, description="Model MAE in ticks (for CI)")


@router.post("/api/microstructure/slippage-predict")
def predict_slippage_endpoint(req: SlippagePredictRequest) -> dict[str, Any]:
    """Predict slippage for a trade using a calibrated model."""
    from mentat.microstructure.slippage import SlippageModelResult, predict_slippage

    model = SlippageModelResult(
        coefficients=req.model_coefficients,
        r_squared=0.0,
        mae_ticks=req.model_mae_ticks,
        n_observations=0,
    )

    result = predict_slippage(
        model,
        req.order_size,
        req.spread_ticks,
        req.depth,
        req.volatility,
    )

    return {
        "predicted_slippage_ticks": result.predicted_slippage_ticks,
        "confidence_interval": list(result.confidence_interval),
        "risk_level": result.risk_level,
    }


# ---------------------------------------------------------------------------
# Microstructure: slippage calibration & rolling Kyle's lambda (M12 completion)
# ---------------------------------------------------------------------------

class SlippageCalibrateRequest(BaseModel):
    """Request to calibrate a slippage model from observed data."""

    order_sizes: list[float] = Field(..., min_length=20, description="Observed order sizes")
    spreads_ticks: list[float] = Field(..., min_length=20, description="Bid-ask spread in ticks (cents)")
    depths: list[float] = Field(..., min_length=20, description="Market depth at time of trade")
    volatilities: list[float] = Field(..., min_length=20, description="Realized volatility")
    actual_slippage_ticks: list[float] = Field(..., min_length=20, description="Observed slippage in ticks (cents)")


@router.post("/api/microstructure/slippage-calibrate")
def slippage_calibrate_endpoint(req: SlippageCalibrateRequest) -> dict[str, Any]:
    """Calibrate a slippage model from observed trade data."""
    import numpy as np

    from mentat.microstructure.slippage import calibrate_slippage_model

    arrays = [req.order_sizes, req.spreads_ticks, req.depths, req.volatilities, req.actual_slippage_ticks]
    lengths = [len(a) for a in arrays]
    if len(set(lengths)) != 1:
        raise HTTPException(status_code=400, detail=f"All arrays must have the same length, got {lengths}")

    try:
        result = calibrate_slippage_model(
            np.array(req.order_sizes),
            np.array(req.spreads_ticks),
            np.array(req.depths),
            np.array(req.volatilities),
            np.array(req.actual_slippage_ticks),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "coefficients": result.coefficients,
        "r_squared": result.r_squared,
        "mae_ticks": result.mae_ticks,
        "n_observations": result.n_observations,
        "feature_names": result.feature_names,
    }


class RollingKyleLambdaRequest(BaseModel):
    """Request to compute rolling Kyle's lambda."""

    prices: list[float] = Field(..., min_length=2, description="Price series")
    volumes: list[float] = Field(..., min_length=2, description="Volume series")
    sides: list[float] | None = Field(None, description="Trade sides (-1/+1); inferred if omitted")
    window: int = Field(100, ge=2, description="Rolling window size")
    min_observations: int = Field(30, ge=2, description="Minimum observations per window")


@router.post("/api/microstructure/rolling-kyle-lambda")
def rolling_kyle_lambda_endpoint(req: RollingKyleLambdaRequest) -> list[dict[str, Any]]:
    """Compute Kyle's lambda over a rolling window."""
    import numpy as np

    from mentat.microstructure.kyle_lambda import rolling_kyle_lambda

    if len(req.prices) != len(req.volumes):
        raise HTTPException(status_code=400, detail="prices and volumes must have the same length")
    if req.sides is not None and len(req.sides) != len(req.prices):
        raise HTTPException(status_code=400, detail="sides must have the same length as prices")
    if len(req.prices) > 10_000:
        raise HTTPException(status_code=400, detail="Input exceeds 10,000 points limit")

    try:
        results = rolling_kyle_lambda(
            np.array(req.prices),
            np.array(req.volumes),
            sides=np.array(req.sides) if req.sides is not None else None,
            window=req.window,
            min_observations=req.min_observations,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return results
