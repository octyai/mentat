from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from mentat.api.singletons import (
    _artifacts_dir,
    _ruin_store,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["risk"])


class RuinAnalyzeRequest(BaseModel):
    """Request to run a ruin analysis."""

    trade_pnls: list[float] = Field(..., min_length=2, description="List of per-trade PnLs")
    name: str | None = Field(None, description="Optional job name")
    starting_equity: float = Field(100_000.0, gt=0, description="Starting equity")
    n_runs: int = Field(1000, ge=10, description="Number of Monte Carlo runs")
    block_length: int = Field(5, ge=1, description="Block bootstrap length")
    ruin_threshold: float = Field(0.5, gt=0, lt=1, description="Ruin threshold (fraction of equity)")
    fractions: list[float] | None = Field(None, description="Custom position fractions to evaluate")
    scenarios: list[dict[str, Any]] | None = Field(None, description="Stress-test scenarios")
    seed: int = Field(42, description="Random seed")
    output_dir: str | None = Field(None, description="Custom output directory")


@router.post("/api/ruin/analyze")
def submit_ruin_analysis(req: RuinAnalyzeRequest) -> dict[str, Any]:
    """Submit a ruin analysis job: runs build_ruin_bundle synchronously."""
    from mentat.backtest.ruin import build_ruin_bundle

    job_id = uuid4().hex[:12]
    out_dir = Path(req.output_dir) if req.output_dir else (_artifacts_dir() / f"ruin_{job_id}")
    out_dir.mkdir(parents=True, exist_ok=True)

    job: dict[str, Any] = {
        "id": job_id,
        "status": "running",
        "name": req.name or f"ruin_{job_id}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request": req.model_dump(),
    }

    try:
        kwargs: dict[str, Any] = {
            "trade_pnls": req.trade_pnls,
            "output_dir": out_dir,
            "starting_equity": req.starting_equity,
            "n_runs": req.n_runs,
            "block_length": req.block_length,
            "ruin_threshold": req.ruin_threshold,
            "seed": req.seed,
        }
        if req.name:
            kwargs["name"] = req.name
        if req.fractions is not None:
            kwargs["fractions"] = req.fractions
        if req.scenarios is not None:
            kwargs["scenarios"] = req.scenarios

        bundle_path = build_ruin_bundle(**kwargs)

        # Read ruin curve summary
        ruin_curve: dict[str, Any] = {}
        curve_path = bundle_path / "ruin_curve.json"
        if curve_path.is_file():
            ruin_curve = json.loads(curve_path.read_text())

        trade_stats = ruin_curve.get("trade_stats", {})
        sizing_bands = ruin_curve.get("sizing_bands", {})

        job["status"] = "completed"
        job["bundle_path"] = str(bundle_path)
        job["n_trades"] = trade_stats.get("n_trades")
        job["moderate_fraction"] = sizing_bands.get("moderate")
        job["ruin_curve"] = ruin_curve

    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        logger.exception("Ruin analysis job %s failed", job_id)

    _ruin_store.insert(job_id, job)
    return job


@router.get("/api/ruin/jobs")
def list_ruin_jobs() -> list[dict[str, Any]]:
    """List ruin analysis jobs (newest first). Returns summary fields."""
    return [
        {
            "id": job["id"],
            "status": job["status"],
            "name": job.get("name"),
            "created_at": job.get("created_at"),
            "n_trades": job.get("n_trades"),
            "moderate_fraction": job.get("moderate_fraction"),
        }
        for job in _ruin_store.list_jobs()
    ]


@router.get("/api/ruin/jobs/{job_id}")
def get_ruin_job(job_id: str) -> dict[str, Any]:
    """Get full detail for a ruin analysis job."""
    job = _ruin_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Ruin job not found: {job_id}")
    return job


class StrategyDriftCheckRequest(BaseModel):
    returns: list[float] = Field(..., description="Strategy return series", min_length=20)
    signals: list[float] | None = Field(None, description="Model signal series")
    forward_returns: list[float] | None = Field(None, description="Actual forward returns")
    training_returns: list[float] | None = Field(None, description="Training period returns")
    window_size: int = Field(30, ge=5, le=200, description="Rolling window size")


@router.post("/api/strategy-drift/check")
def check_strategy_drift(req: StrategyDriftCheckRequest) -> dict[str, Any]:
    """Run strategy drift detection on provided return/signal data."""
    from mentat.analytics.strategy_drift import StrategyDriftDetector
    detector = StrategyDriftDetector(
        returns=req.returns,
        signals=req.signals,
        forward_returns=req.forward_returns,
        training_returns=req.training_returns,
        window_size=req.window_size,
    )
    score = detector.compute_drift_score()
    sharpe = detector.detect_sharpe_decay()
    ic = detector.detect_signal_aging()
    regime = detector.detect_regime_mismatch()
    return {
        "drift_score": score.to_dict(),
        "sharpe_decay": sharpe.to_dict(),
        "signal_aging": ic.to_dict(),
        "regime_mismatch": regime.to_dict(),
    }


# ---------------------------------------------------------------------------
# Kelly Criterion Position Sizing
# ---------------------------------------------------------------------------

class KellySizingRequest(BaseModel):
    """Request for Kelly criterion sizing."""
    win_rate: float | None = Field(None, ge=0.001, le=0.999, description="Win rate (for binary method)")
    payoff_ratio: float | None = Field(None, gt=0, description="Avg win / avg loss (for binary method)")
    trade_pnls: list[float] | None = Field(None, description="Historical trade PnLs (for from-trades method)")
    returns: list[float] | None = Field(None, min_length=2, description="Return series (for general method)")
    starting_equity: float = Field(100_000, gt=0, description="Starting equity for PnL-to-return conversion")
    fraction: float = Field(0.5, gt=0, le=1, description="Fractional Kelly multiplier")
    method: str = Field("auto", description="Method: 'binary', 'general', 'auto'")


@router.post("/api/kelly/sizing")
def kelly_sizing(req: KellySizingRequest) -> dict[str, Any]:
    """Compute Kelly criterion position sizing."""
    from mentat.analytics.kelly import (
        compute_kelly_binary,
        compute_kelly_from_trades,
        compute_kelly_general,
    )
    if req.win_rate is not None and req.payoff_ratio is not None:
        result = compute_kelly_binary(req.win_rate, req.payoff_ratio, fraction=req.fraction)
    elif req.trade_pnls is not None:
        result = compute_kelly_from_trades(
            req.trade_pnls, req.starting_equity, fraction=req.fraction, method=req.method,
        )
    elif req.returns is not None:
        result = compute_kelly_general(req.returns, fraction=req.fraction)
    else:
        raise HTTPException(status_code=400, detail="Provide win_rate+payoff_ratio, trade_pnls, or returns")
    return result.to_dict()


@router.post("/api/kelly/ruin")
def kelly_ruin(req: KellySizingRequest) -> dict[str, Any]:
    """Compute Kelly sizing with ruin probability estimate."""
    from mentat.analytics.kelly import (
        compute_kelly_adjusted_ruin,
        compute_kelly_binary,
        compute_kelly_from_trades,
        compute_kelly_general,
    )
    if req.win_rate is not None and req.payoff_ratio is not None:
        kelly = compute_kelly_binary(req.win_rate, req.payoff_ratio, fraction=req.fraction)
    elif req.trade_pnls is not None:
        kelly = compute_kelly_from_trades(
            req.trade_pnls, req.starting_equity, fraction=req.fraction, method=req.method,
        )
    elif req.returns is not None:
        kelly = compute_kelly_general(req.returns, fraction=req.fraction)
    else:
        raise HTTPException(status_code=400, detail="Provide win_rate+payoff_ratio, trade_pnls, or returns")
    ruin = compute_kelly_adjusted_ruin(kelly, starting_equity=req.starting_equity)
    return {"kelly": kelly.to_dict(), "ruin": ruin}


# ---------------------------------------------------------------------------
# Tail Risk / CVaR Analytics
# ---------------------------------------------------------------------------

class TailRiskRequest(BaseModel):
    """Request for tail risk analysis."""
    returns: list[float] = Field(..., min_length=10, description="Return series")
    confidence: float = Field(0.95, gt=0.5, lt=1.0, description="Confidence level for CVaR")
    component_returns: dict[str, list[float]] | None = Field(None, description="Component returns for ES decomposition")


@router.post("/api/tail-risk/analyze")
def tail_risk_analyze(req: TailRiskRequest) -> dict[str, Any]:
    """Comprehensive tail risk analysis: CVaR, EVT, stress tests."""
    from mentat.analytics.tail_risk import TailRiskAnalyzer
    analyzer = TailRiskAnalyzer(req.returns)
    return analyzer.generate_report(confidence=req.confidence)


@router.post("/api/tail-risk/cvar")
def tail_risk_cvar(req: TailRiskRequest) -> dict[str, Any]:
    """Compute historical and parametric CVaR."""
    from mentat.analytics.tail_risk import TailRiskAnalyzer
    analyzer = TailRiskAnalyzer(req.returns)
    return {
        "historical": analyzer.compute_historical_cvar(req.confidence).to_dict(),
        "parametric": analyzer.compute_parametric_cvar(req.confidence).to_dict(),
    }


@router.post("/api/tail-risk/stress-test")
def tail_risk_stress_test(req: TailRiskRequest) -> dict[str, Any]:
    """Run stress test scenarios on return distribution."""
    from mentat.analytics.tail_risk import TailRiskAnalyzer
    analyzer = TailRiskAnalyzer(req.returns)
    results = analyzer.run_stress_test(confidence=req.confidence)
    return {"scenarios": [r.to_dict() for r in results]}


# ---------------------------------------------------------------------------
# Execution Algorithm Optimization
# ---------------------------------------------------------------------------

class ExecAlgoRequest(BaseModel):
    """Request for execution algorithm simulation."""
    prices: list[float] = Field(..., min_length=2, description="Price series")
    volumes: list[float] = Field(..., min_length=2, description="Volume series")
    total_order_size: float = Field(..., gt=0, description="Total order size")
    reference_price: float | None = Field(None, description="Decision price (default: first price)")
    kyle_lambda: float = Field(0.0001, ge=0, description="Kyle's lambda for optimal split")
    n_slices: int | None = Field(None, ge=1, description="Number of slices")


@router.post("/api/exec-algos/compare")
def exec_algos_compare(req: ExecAlgoRequest) -> dict[str, Any]:
    """Compare TWAP, VWAP, and optimal split algorithms."""
    from mentat.analytics.exec_algos import ExecAlgoSimulator
    sim = ExecAlgoSimulator(req.prices, req.volumes, req.total_order_size, req.reference_price)
    result = sim.compare_algorithms(kyle_lambda=req.kyle_lambda, n_slices=req.n_slices)
    return result.to_dict()


@router.post("/api/exec-algos/simulate")
def exec_algos_simulate(
    req: ExecAlgoRequest,
    algorithm: str = Query("twap", description="Algorithm: twap, vwap, optimal_split"),
) -> dict[str, Any]:
    """Simulate a specific execution algorithm."""
    from mentat.analytics.exec_algos import ExecAlgoSimulator
    sim = ExecAlgoSimulator(req.prices, req.volumes, req.total_order_size, req.reference_price)
    if algorithm == "twap":
        result = sim.simulate_twap(req.n_slices)
    elif algorithm == "vwap":
        result = sim.simulate_vwap(req.n_slices)
    elif algorithm == "optimal_split":
        result = sim.simulate_optimal_split(req.kyle_lambda, req.n_slices)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown algorithm: {algorithm}")
    return result.to_dict()


@router.post("/api/exec-algos/optimal-split")
def exec_algos_optimal_split(
    total_size: float = Query(..., gt=0, description="Total order size"),
    kyle_lambda: float = Query(..., ge=0, description="Kyle's lambda"),
    n_slices: int = Query(10, ge=1, description="Number of slices"),
) -> dict[str, Any]:
    """Compute optimal order splitting using Kyle's lambda."""
    from mentat.analytics.exec_algos import compute_optimal_split
    result = compute_optimal_split(total_size, kyle_lambda, n_slices)
    return result.to_dict()
