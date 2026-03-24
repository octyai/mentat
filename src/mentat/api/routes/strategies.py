from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from mentat.api.singletons import (
    _get_ab_registry,
    _get_strategy_registry,
    _now_iso8601,
    _resolve_path,
    _base_dir,
    _models_dir,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["strategies"])


# ---------------------------------------------------------------------------
# Strategy lifecycle
# ---------------------------------------------------------------------------


@router.get("/api/strategies")
def list_strategies(
    status: str | None = Query(None, description="Filter by status: draft, validated, active, retired"),
) -> list[dict[str, Any]]:
    """List strategy artifacts, optionally filtered by status."""
    reg = _get_strategy_registry()
    strategies = reg.list(status=status)
    return [
        {
            "id": s["id"],
            "name": s["name"],
            "version": s["version"],
            "status": s["status"],
            "compatibility_version": s["compatibility_version"],
            "bundle_type": s["bundle_type"],
            "created_at": s["created_at"],
        }
        for s in strategies
    ]


@router.get("/api/strategies/{strategy_id}")
def get_strategy(strategy_id: str) -> dict[str, Any]:
    """Get detailed strategy information."""
    reg = _get_strategy_registry()
    entry = reg.get(strategy_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Strategy not found: {strategy_id}")
    return {
        "id": entry["id"],
        "name": entry["name"],
        "version": entry["version"],
        "status": entry["status"],
        "compatibility_version": entry["compatibility_version"],
        "bundle_type": entry["bundle_type"],
        "created_at": entry["created_at"],
        "path": entry["path"],
        "spec": entry["spec"],
    }


class StrategyStatusUpdate(BaseModel):
    status: str = Field(..., description="Target status: validated, active, retired")


@router.post("/api/strategies/{strategy_id}/activate")
def update_strategy_status(strategy_id: str, body: StrategyStatusUpdate) -> dict[str, Any]:
    """Update strategy status (lifecycle transition)."""
    reg = _get_strategy_registry()
    try:
        entry = reg.update_status(strategy_id, body.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": entry["id"], "status": entry["status"], "message": f"Status updated to {entry['status']}"}


@router.post("/api/strategies/{strategy_id}/validate")
def validate_strategy_endpoint(strategy_id: str) -> dict[str, Any]:
    """Run dry-run validation on a strategy artifact."""
    reg = _get_strategy_registry()
    entry = reg.get(strategy_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Strategy not found: {strategy_id}")

    from mentat.inference.dry_run import validate_strategy
    result = validate_strategy(Path(entry["path"]))
    return result


# ---------------------------------------------------------------------------
# Venue discovery
# ---------------------------------------------------------------------------


@router.get("/api/venues")
def list_venues_endpoint() -> list[dict[str, Any]]:
    """List all registered venue adapters."""
    from mentat.venues.registry import list_venues as _list_venues
    return _list_venues()


# ---------------------------------------------------------------------------
# Model A/B testing
# ---------------------------------------------------------------------------


class ABTestRequest(BaseModel):
    """Request to run an A/B test comparing champion vs challenger model bundles."""

    champion_model_dir: str = Field(..., description="Bundle directory name (under models/) for the champion model")
    challenger_model_dir: str = Field(..., description="Bundle directory name (under models/) for the challenger model")
    data_path: str = Field(..., description="Path to parquet data file for backtesting")
    stat_method: str = Field("paired_ttest", description="Statistical test method: 'paired_ttest' or 'bootstrap_ci'")
    alpha: float = Field(0.05, ge=0.001, le=0.5, description="Significance level")
    promotion_policy: str = Field("all", description="Promotion policy: 'all' or 'any'")
    metrics: list[str] = Field(
        default_factory=lambda: ["net_pnl", "sharpe_ratio", "max_drawdown"],
        description="Metrics to compare",
    )


@router.post("/api/ab-tests")
def run_ab_test_endpoint(req: ABTestRequest) -> dict[str, Any]:
    """Run a model A/B test comparing champion vs challenger on historical data.

    Both models are loaded from their bundle directories under MENTAT_MODELS_DIR.
    Returns statistical comparison results and saves to the AB test registry.
    """
    import pandas as pd
    from mentat.backtest.ab_test import ABTestConfig, run_ab_test
    from mentat.backtest.runner import BacktestConfig

    root = _models_dir()
    base = _base_dir()

    # Resolve model directories
    champ_dir = root / req.champion_model_dir
    chall_dir = root / req.challenger_model_dir
    if not champ_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Champion model dir not found: {req.champion_model_dir}")
    if not chall_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Challenger model dir not found: {req.challenger_model_dir}")

    # Resolve ONNX paths in each bundle dir
    champ_onnx_files = list(champ_dir.glob("*.onnx"))
    chall_onnx_files = list(chall_dir.glob("*.onnx"))
    if not champ_onnx_files:
        raise HTTPException(status_code=400, detail=f"No ONNX file in champion dir: {req.champion_model_dir}")
    if not chall_onnx_files:
        raise HTTPException(status_code=400, detail=f"No ONNX file in challenger dir: {req.challenger_model_dir}")

    champ_onnx = champ_onnx_files[0]
    chall_onnx = chall_onnx_files[0]
    champ_fc = champ_dir / f"{champ_onnx.stem}_feature_config.json"
    chall_fc = chall_dir / f"{chall_onnx.stem}_feature_config.json"

    if not champ_fc.is_file():
        raise HTTPException(status_code=400, detail=f"Feature config missing for champion: {champ_onnx.stem}")
    if not chall_fc.is_file():
        raise HTTPException(status_code=400, detail=f"Feature config missing for challenger: {chall_onnx.stem}")

    # Resolve data
    data_path = _resolve_path(req.data_path, base)
    if not data_path.is_file():
        raise HTTPException(status_code=400, detail=f"Data file not found: {req.data_path}")

    try:
        df = pd.read_parquet(data_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read parquet: {e}")

    # Load feature configs and build ONNX predict functions
    try:
        with open(champ_fc) as f:
            champ_fc_data = json.load(f)
        with open(chall_fc) as f:
            chall_fc_data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(status_code=500, detail=f"Failed to read feature configs: {e}")

    def _make_onnx_predict(onnx_path: Path, fc_data: dict[str, Any]) -> tuple[Any, list[str]]:
        """Return a predict function backed by an ONNX session."""
        try:
            import onnxruntime as rt
            import numpy as np
        except ImportError as e:
            raise HTTPException(status_code=500, detail=f"onnxruntime not available: {e}")
        sess = rt.InferenceSession(str(onnx_path))
        input_name = sess.get_inputs()[0].name
        feature_names: list[str] = fc_data.get("feature_names", [])

        def predict(X: Any) -> Any:
            X_arr = np.array(X, dtype=np.float32)
            out = sess.run(None, {input_name: X_arr})
            # Binary classifier: return probability of class 1
            prob = out[1] if len(out) > 1 else out[0]
            if hasattr(prob, "tolist"):
                prob = prob.tolist()
            if isinstance(prob, list) and len(prob) > 0 and isinstance(prob[0], list):
                return [row[1] for row in prob]
            return prob

        return predict, feature_names

    try:
        champ_predict_fn, champ_features = _make_onnx_predict(champ_onnx, champ_fc_data)
        chall_predict_fn, chall_features = _make_onnx_predict(chall_onnx, chall_fc_data)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load ONNX models: {e}")

    config = ABTestConfig(
        champion_id=champ_onnx.stem,
        challenger_id=chall_onnx.stem,
        stat_method=req.stat_method,
        alpha=req.alpha,
        promotion_policy=req.promotion_policy,
        metrics=req.metrics,
        backtest_config=BacktestConfig(),
    )

    test_id = str(uuid4())
    try:
        result = run_ab_test(
            df,
            champion_model=None,
            challenger_model=None,
            config=config,
            test_id=test_id,
            champion_predict_fn=champ_predict_fn,
            challenger_predict_fn=chall_predict_fn,
        )
    except Exception as e:
        logger.exception("A/B test failed")
        raise HTTPException(status_code=500, detail=f"A/B test failed: {e}")

    result_dict = result.to_dict()
    result_dict["test_id"] = test_id
    result_dict["created_at"] = _now_iso8601()
    result_dict["champion_model_dir"] = req.champion_model_dir
    result_dict["challenger_model_dir"] = req.challenger_model_dir

    registry = _get_ab_registry()
    registry.scan()
    registry.save(test_id, result_dict)

    return result_dict


@router.get("/api/ab-tests")
def list_ab_tests(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[dict[str, Any]]:
    """List all A/B test results (newest first)."""
    registry = _get_ab_registry()
    registry.scan()
    return registry.list(limit=limit, offset=offset)


@router.get("/api/ab-tests/{test_id}")
def get_ab_test(test_id: str) -> dict[str, Any]:
    """Get a specific A/B test result by ID."""
    registry = _get_ab_registry()
    registry.scan()
    result = registry.get(test_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"A/B test not found: {test_id}")
    return result


@router.delete("/api/ab-tests/{test_id}")
def delete_ab_test(test_id: str) -> dict[str, Any]:
    """Delete a specific A/B test result."""
    registry = _get_ab_registry()
    registry.scan()
    deleted = registry.delete(test_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"A/B test not found: {test_id}")
    return {"test_id": test_id, "status": "deleted"}


# ---------------------------------------------------------------------------
# Kalshi bundle
# ---------------------------------------------------------------------------


class KalshiBundleRequest(BaseModel):
    """Request to build a Kalshi edge bundle."""

    market_meta: dict[str, Any] = Field(default_factory=dict, description="Kalshi market metadata dict")
    trades_data: list[dict[str, Any]] = Field(..., description="List of trade dicts (ticker, price, size, side, timestamp_ms, etc.)")
    output_dir: str | None = Field(None, description="Output directory for the bundle (optional, uses temp dir if omitted)")


@router.post("/api/kalshi/bundle")
def build_kalshi_bundle_endpoint(req: KalshiBundleRequest) -> dict[str, Any]:
    """Build a Kalshi edge bundle from trade data and market metadata.

    Runs the full Kalshi analysis pipeline: features, fair value, edge, classification.
    Returns bundle artifacts as a result dict.
    """
    from mentat.kalshi.bundle import build_kalshi_bundle

    use_temp = req.output_dir is None
    out_dir: Path
    if use_temp:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="mentat_kalshi_")
        tmp = tmp_ctx.__enter__()
        out_dir = Path(tmp) / "bundle"
    else:
        out_dir = Path(req.output_dir or ".").resolve()

    try:
        build_kalshi_bundle(
            trade_data=req.trades_data,
            output_dir=out_dir,
            market_meta=req.market_meta or None,
        )
        # Read back artifacts
        result: dict[str, Any] = {"output_dir": str(out_dir)}
        for json_file in sorted(out_dir.glob("*.json")):
            try:
                result[json_file.stem] = json.loads(json_file.read_text())
            except (json.JSONDecodeError, OSError):
                pass
        report_path = out_dir / "report.md"
        if report_path.is_file():
            result["report"] = report_path.read_text()
    except Exception as e:
        logger.exception("Kalshi bundle build failed")
        raise HTTPException(status_code=500, detail=f"Bundle build failed: {e}")
    finally:
        if use_temp:
            try:
                tmp_ctx.__exit__(None, None, None)
            except Exception:
                pass

    return result


# ---------------------------------------------------------------------------
# Strategy A/B roles
# ---------------------------------------------------------------------------


class ABRoleRequest(BaseModel):
    """Request to set A/B role on a strategy."""

    role: str = Field(..., description="A/B role: 'champion', 'challenger', or 'none'")


@router.post("/api/strategies/{strategy_id}/ab-role")
def set_strategy_ab_role(strategy_id: str, body: ABRoleRequest) -> dict[str, Any]:
    """Set A/B testing role (champion/challenger/none) for a strategy.

    Persists ab_role to strategy_spec.json on disk.
    """
    reg = _get_strategy_registry()
    try:
        entry = reg.set_ab_role(strategy_id, body.role)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "id": entry["id"],
        "ab_role": entry.get("ab_role"),
        "message": f"ab_role set to {body.role}",
    }


@router.get("/api/strategies/ab-roles")
def list_strategies_by_ab_role(
    role: str | None = Query(None, description="Filter by role: champion or challenger"),
) -> list[dict[str, Any]]:
    """List strategies filtered by A/B role.

    If role is omitted, returns all strategies that have an ab_role set.
    """
    reg = _get_strategy_registry()
    if role:
        entries = reg.list_by_role(role)
    else:
        # Return all that have any ab_role
        all_entries = reg.list()
        entries = [e for e in all_entries if e.get("ab_role")]
    return [
        {
            "id": e["id"],
            "name": e["name"],
            "version": e["version"],
            "status": e["status"],
            "ab_role": e.get("ab_role"),
            "bundle_type": e["bundle_type"],
            "created_at": e["created_at"],
        }
        for e in entries
    ]
