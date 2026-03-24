from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from mentat.api.singletons import (
    _artifacts_dir,
    _base_dir,
    _inference_store,
    _resolve_path,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["inference"])


class InferenceJobRequest(BaseModel):
    """Request to submit a strategy inference job."""

    trade_data_path: str = Field(..., description="Path to trade data CSV/JSON/Parquet")
    name: str | None = Field(None, description="Optional job name")
    alpha: float = Field(0.05, gt=0, lt=1, description="Significance level")
    run_rules: bool = Field(True, description="Run rule extraction")
    run_validation: bool = Field(True, description="Run walk-forward validation")
    n_folds: int = Field(5, ge=2, description="Number of CV folds")
    max_depth: int = Field(4, ge=1, description="Max decision tree depth")
    n_placebo_shuffles: int = Field(100, ge=10, description="Number of placebo shuffles")
    max_delay_steps: int = Field(10, ge=1, description="Max delay steps for latency sensitivity")
    random_state: int = Field(42, description="Random seed")
    output_dir: str | None = Field(None, description="Custom output directory")


@router.post("/api/inference/jobs")
def submit_inference_job(req: InferenceJobRequest) -> dict[str, Any]:
    """Submit a strategy inference job: runs build_strategy_inference_bundle synchronously."""
    import time as _time
    from mentat.api.prometheus import INFERENCE_COUNT, TRAINING_DURATION
    from mentat.inference.bundle import build_strategy_inference_bundle

    INFERENCE_COUNT.inc()
    _t0 = _time.monotonic()

    # Validate path exists
    base = _base_dir()
    trade_path = _resolve_path(req.trade_data_path, base)
    if not trade_path.is_file():
        raise HTTPException(status_code=400, detail=f"Trade data file not found: {req.trade_data_path}")

    job_id = uuid4().hex[:12]
    out_dir = Path(req.output_dir) if req.output_dir else (_artifacts_dir() / f"inference_{job_id}")
    out_dir.mkdir(parents=True, exist_ok=True)

    job: dict[str, Any] = {
        "id": job_id,
        "status": "running",
        "name": req.name or f"inference_{job_id}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request": req.model_dump(),
    }

    try:
        bundle_path = build_strategy_inference_bundle(
            trade_data_path=trade_path,
            output_dir=out_dir,
            name=req.name,
            alpha=req.alpha,
            run_rules=req.run_rules,
            run_validation=req.run_validation,
            n_folds=req.n_folds,
            max_depth=req.max_depth,
            n_placebo_shuffles=req.n_placebo_shuffles,
            max_delay_steps=req.max_delay_steps,
            random_state=req.random_state,
        )

        # Read summary from bundle artifacts
        account_stats: dict[str, Any] = {}
        hyp_results: dict[str, Any] = {}
        stats_path = bundle_path / "account_stats.json"
        hyp_path = bundle_path / "hypothesis_results.json"
        if stats_path.is_file():
            account_stats = json.loads(stats_path.read_text())
        if hyp_path.is_file():
            hyp_results = json.loads(hyp_path.read_text())

        job["status"] = "completed"
        job["bundle_path"] = str(bundle_path)
        job["n_trades"] = account_stats.get("n_trades")
        job["win_rate"] = account_stats.get("win_rate")
        job["n_significant"] = hyp_results.get("n_significant")
        job["account_stats"] = account_stats
        job["hypothesis_results"] = hyp_results

    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        logger.exception("Inference job %s failed", job_id)

    TRAINING_DURATION.labels(stage="inference_bundle").observe(_time.monotonic() - _t0)
    _inference_store.insert(job_id, job)
    return job


@router.get("/api/inference/jobs")
def list_inference_jobs() -> list[dict[str, Any]]:
    """List inference jobs (newest first). Returns summary fields."""
    return [
        {
            "id": job["id"],
            "status": job["status"],
            "name": job.get("name"),
            "created_at": job.get("created_at"),
            "n_trades": job.get("n_trades"),
            "win_rate": job.get("win_rate"),
            "n_significant": job.get("n_significant"),
        }
        for job in _inference_store.list_jobs()
    ]


@router.get("/api/inference/jobs/{job_id}")
def get_inference_job(job_id: str) -> dict[str, Any]:
    """Get full detail for an inference job."""
    job = _inference_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Inference job not found: {job_id}")
    return job


@router.post("/api/inference/jobs/{job_id}/promote")
def promote_inference_job(job_id: str) -> dict[str, Any]:
    """Promote a completed inference job to a strategy artifact bundle."""
    from mentat.inference.artifact import build_strategy_artifact_bundle

    job = _inference_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Inference job not found: {job_id}")
    if job.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Only completed jobs can be promoted")

    req_data = job.get("request", {})
    base = _base_dir()
    trade_path = _resolve_path(req_data["trade_data_path"], base)

    artifact_dir = _artifacts_dir() / f"strategy_artifact_{job_id}"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    try:
        artifact_path = build_strategy_artifact_bundle(
            trade_data_path=trade_path,
            output_dir=artifact_dir,
            name=req_data.get("name"),
            alpha=req_data.get("alpha", 0.05),
            n_folds=req_data.get("n_folds", 5),
            max_depth=req_data.get("max_depth", 4),
            n_placebo_shuffles=req_data.get("n_placebo_shuffles", 100),
            max_delay_steps=req_data.get("max_delay_steps", 10),
            random_state=req_data.get("random_state", 42),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Promotion failed: {e}")

    job["artifact_path"] = str(artifact_path)
    _inference_store.insert(job_id, job)

    return {"job_id": job_id, "artifact_path": str(artifact_path), "status": "promoted"}
