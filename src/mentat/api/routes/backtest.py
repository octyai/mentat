from __future__ import annotations

import logging
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from mentat.api.singletons import (
    _backtest_store,
    _base_dir,
    _now_iso8601,
    _param_search_store,
    _resolve_path,
)
from mentat.backtest import run_backtest_onnx, run_monte_carlo
from mentat.pipeline.run import PipelineConfig
from mentat.tuning.search import TUNEABLE_PARAMS, run_grid_search, run_random_search

logger = logging.getLogger(__name__)

router = APIRouter(tags=["backtest"])

_PIPELINE_CONFIG_FIELDS = {f.name for f in fields(PipelineConfig)}


# ── Pydantic Models ────────────────────────────────────────────────────────────


class BacktestRequest(BaseModel):
    data_path: str
    onnx_path: str
    feature_config_path: str
    include_equity_curve: bool = False
    run_monte_carlo: bool = False
    num_monte_carlo_runs: int = 100
    symbol: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class ParameterSearchRequest(BaseModel):
    """Request for hyperparameter search (grid/random) over pipeline config."""

    data_path: str
    search_space: dict[str, list[Any]]
    method: Literal["grid", "random"] = "grid"
    n_trials: int = 20  # only used when method == "random"
    metric: Literal["sharpe_ratio", "net_pnl", "-max_drawdown"] = "sharpe_ratio"
    random_state: int = 42
    keep_trials: bool = True
    output_dir: str | None = None
    model_name: str = "model"
    pipeline_overrides: dict[str, Any] = Field(default_factory=dict)


class CopyTradingBacktestRequest(BaseModel):
    """Request body for copy-trading backtest."""
    leader_streams: list[dict[str, Any]]
    starting_equity: float = 100_000.0
    rebalance_every_n_trades: int = 50
    min_quality: float = 40.0
    min_trades_per_leader: int = 10
    max_venue_pct: float = 0.60
    max_weight_per_leader: float = 0.15
    fee_adjusted: bool = True
    include_slippage: bool = True
    allocation_method: str = "edge_weighted"
    # Execution friction modeling
    gate_rejection_rate: float = 0.0
    latency_decay_enabled: bool = False
    regime_sizing_enabled: bool = False
    drawdown_throttle_enabled: bool = False
    drawdown_threshold_pct: float = 0.05
    drawdown_floor_pct: float = 0.10
    drawdown_max_pct: float = 0.30


# ── Helpers ────────────────────────────────────────────────────────────────────


def _normalize_search_space(search_space: dict[str, list[Any]]) -> dict[str, list[Any]]:
    if not search_space:
        raise HTTPException(status_code=400, detail="search_space must include at least one parameter")
    normalized: dict[str, list[Any]] = {}
    for key, values in search_space.items():
        if key not in TUNEABLE_PARAMS:
            raise HTTPException(status_code=400, detail=f"Unsupported search parameter: {key}")
        if not isinstance(values, list) or not values:
            raise HTTPException(status_code=400, detail=f"search_space[{key}] must be a non-empty array")
        casted: list[Any] = []
        caster = TUNEABLE_PARAMS[key]
        for v in values:
            try:
                casted.append(caster(v))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"Invalid value for search_space[{key}]: {v!r}")
        normalized[key] = casted
    return normalized


def _build_pipeline_config_for_search(req: ParameterSearchRequest, job_id: str) -> PipelineConfig:
    kwargs: dict[str, Any] = {
        "data_path": req.data_path,
        "output_dir": req.output_dir or str((Path.cwd() / ".mentat" / "search_jobs" / job_id).resolve()),
        "model_name": req.model_name,
    }
    for key, value in req.pipeline_overrides.items():
        if key not in _PIPELINE_CONFIG_FIELDS:
            raise HTTPException(status_code=400, detail=f"Unknown pipeline override: {key}")
        if key in ("data_path", "output_dir", "model_name"):
            raise HTTPException(status_code=400, detail=f"pipeline_overrides cannot set reserved field: {key}")
        if key == "hidden_layer_sizes" and isinstance(value, list):
            value = tuple(int(v) for v in value)
        kwargs[key] = value
    try:
        return PipelineConfig(**kwargs)
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid pipeline overrides: {e}")


def _parameter_search_job_list_item(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": job["id"],
        "status": job["status"],
        "created_at": job["created_at"],
        "method": job.get("method"),
        "metric": job.get("metric"),
        "num_trials": job.get("num_trials"),
        "num_succeeded": job.get("num_succeeded"),
        "best_sharpe": job.get("best_sharpe"),
        "best_net_pnl": job.get("best_net_pnl"),
    }


def _record_parameter_search_job(
    req: ParameterSearchRequest,
    *,
    status: Literal["pending", "running", "completed", "failed"],
) -> dict[str, Any]:
    job: dict[str, Any] = {
        "id": str(uuid4()),
        "status": status,
        "created_at": _now_iso8601(),
        "method": req.method,
        "metric": req.metric,
        "num_trials": req.n_trials if req.method == "random" else None,
        "request": req.model_dump(),
    }
    _param_search_store.insert(str(job["id"]), job)
    logger.info("parameter_search job %s status=%s method=%s", job["id"], status, req.method)
    return job


def _run_parameter_search_job(req: ParameterSearchRequest, job: dict[str, Any]) -> dict[str, Any]:
    search_space = _normalize_search_space(req.search_space)
    base_config = _build_pipeline_config_for_search(req, str(job["id"]))
    if req.method == "random":
        n_trials = max(1, int(req.n_trials))
        best_config, best_result, trials = run_random_search(
            base_config,
            search_space,
            n_trials=n_trials,
            metric=req.metric,
            random_state=req.random_state,
            keep_trials=req.keep_trials,
        )
    else:
        best_config, best_result, trials = run_grid_search(
            base_config,
            search_space,
            metric=req.metric,
            keep_trials=req.keep_trials,
        )
    trials_out = [
        {
            "trial_id": int(t.trial_id),
            "params": dict(t.params),
            "sharpe_ratio": float(t.sharpe_ratio),
            "net_pnl": float(t.net_pnl),
            "num_trades": int(t.num_trades),
            "max_drawdown": float(t.max_drawdown),
            "success": bool(t.success),
            "error": t.error,
        }
        for t in trials
    ]
    num_succeeded = sum(1 for t in trials if t.success)
    result: dict[str, Any] = {
        "best_config": {
            "output_dir": str(best_config.output_dir),
            "model_name": best_config.model_name,
        },
        "best_metrics": {
            "sharpe_ratio": float(best_result.backtest_result.sharpe_ratio),
            "net_pnl": float(best_result.backtest_result.net_pnl),
            "sortino_ratio": float(best_result.backtest_result.sortino_ratio),
            "num_trades": int(best_result.backtest_result.num_trades),
            "max_drawdown": float(best_result.backtest_result.max_drawdown),
        },
        "trials": trials_out,
        "num_trials": len(trials_out),
        "num_succeeded": num_succeeded,
    }
    job["status"] = "completed"
    job["result"] = result
    job["num_trials"] = len(trials_out)
    job["num_succeeded"] = num_succeeded
    job["best_sharpe"] = result["best_metrics"]["sharpe_ratio"]
    job["best_net_pnl"] = result["best_metrics"]["net_pnl"]
    _param_search_store.insert(str(job["id"]), job)
    return job


def _job_list_item(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": job["id"],
        "status": job["status"],
        "created_at": job["created_at"],
        "sharpe": job.get("sharpe"),
        "sortino": job.get("sortino"),
        "start_date": job.get("start_date"),
        "end_date": job.get("end_date"),
        "symbol": job.get("symbol"),
    }


def _compare_backtest_jobs_response(
    *,
    selected_ids: list[str] | None = None,
    limit: int = 5,
    include_equity: bool = False,
) -> dict[str, Any]:
    all_jobs = _backtest_store.list_jobs()
    if selected_ids:
        selected_set = set(selected_ids)
        picked = [j for j in all_jobs if str(j.get("id", "")) in selected_set]
    else:
        picked = all_jobs[: max(1, limit)]
    compared: list[dict[str, Any]] = []
    leaderboard: list[dict[str, Any]] = []
    for job in picked:
        jid = str(job.get("id", ""))
        _raw = job.get("result")
        result: dict[str, Any] = _raw if isinstance(_raw, dict) else {}
        entry: dict[str, Any] = {
            "id": jid,
            "status": job.get("status"),
            "created_at": job.get("created_at"),
            "net_pnl": result.get("net_pnl"),
            "sharpe_ratio": result.get("sharpe_ratio"),
            "sortino_ratio": result.get("sortino_ratio"),
            "num_trades": result.get("num_trades"),
            "max_drawdown": result.get("max_drawdown"),
        }
        if include_equity:
            entry["equity_curve"] = result.get("equity_curve")
            entry["trade_pnls"] = result.get("trade_pnls")
        compared.append(entry)
        if isinstance(entry.get("sharpe_ratio"), (int, float)):
            leaderboard.append({"id": jid, "metric": "sharpe_ratio", "value": float(entry["sharpe_ratio"])})
    leaderboard.sort(key=lambda x: x["value"], reverse=True)
    out: dict[str, Any] = {"jobs": compared, "leaderboard": leaderboard}
    if leaderboard:
        out["best_job_id"] = leaderboard[0]["id"]
    return out


def _record_backtest_job(
    req: BacktestRequest,
    *,
    status: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    job: dict[str, Any] = {
        "id": str(uuid4()),
        "status": status,
        "created_at": _now_iso8601(),
        "symbol": req.symbol,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "request": req.model_dump(),
        "result": result,
        "error": error,
    }
    if result is not None:
        job["sharpe"] = result.get("sharpe_ratio")
        job["sortino"] = result.get("sortino_ratio")
    _backtest_store.insert(str(job["id"]), job)
    logger.info("backtest job %s status=%s", job["id"], status)
    return job


def _execute_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Run backtest request and return response payload. Raises HTTPException(400) on input/runtime issues."""
    base = _base_dir()
    try:
        data_path = _resolve_path(req.data_path, base)
        onnx_path = _resolve_path(req.onnx_path, base)
        feature_config_path = _resolve_path(req.feature_config_path, base)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not data_path.is_file():
        raise HTTPException(status_code=400, detail=f"Data file not found: {data_path}")
    if not onnx_path.is_file():
        raise HTTPException(status_code=400, detail=f"ONNX file not found: {onnx_path}")
    if not feature_config_path.is_file():
        raise HTTPException(status_code=400, detail=f"Feature config not found: {feature_config_path}")

    # When Monte Carlo is requested we need trade_pnls; request equity curve for that run only if needed.
    need_equity_for_mc = req.run_monte_carlo and not req.include_equity_curve
    return_curve = req.include_equity_curve or need_equity_for_mc

    try:
        result = run_backtest_onnx(
            data_path,
            onnx_path,
            feature_config_path,
            return_equity_curve=return_curve,
        )
    except (ValueError, FileNotFoundError, NotADirectoryError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    out = asdict(result)
    if not req.include_equity_curve:
        out.pop("equity_curve", None)
        out.pop("trade_pnls", None)

    if req.run_monte_carlo:
        num_runs = max(0, min(req.num_monte_carlo_runs, 10_000))
        starting_equity = result.final_equity - result.net_pnl
        monte_carlo_result = run_monte_carlo(result, num_runs, starting_equity)
        out["monte_carlo"] = asdict(monte_carlo_result)

    return out


# ── Endpoints ──────────────────────────────────────────────────────────────────


@router.get("/api/backtest/jobs")
def list_backtest_jobs() -> dict[str, Any]:
    """List recent backtest jobs for Backtest Lab table (newest first)."""
    jobs = [_job_list_item(j) for j in _backtest_store.list_jobs()]
    return {"jobs": jobs}


@router.get("/api/backtest/jobs/compare")
def compare_backtest_jobs(
    job_ids: str | None = Query(None, description="Comma-separated backtest job ids to compare. Default: newest jobs."),
    limit: int = Query(5, ge=1, le=50, description="Number of recent jobs to compare when job_ids is omitted."),
    include_equity: bool = Query(False, description="Include equity_curve/trade_pnls when present."),
) -> dict[str, Any]:
    """Compare backtest jobs by key metrics (and optional curves) for leaderboard/workflow UIs."""
    selected = [j.strip() for j in job_ids.split(",")] if job_ids else None
    return _compare_backtest_jobs_response(selected_ids=selected, limit=limit, include_equity=include_equity)


@router.get("/api/backtest/jobs/{job_id}")
def get_backtest_job(job_id: str) -> dict[str, Any]:
    """Get one backtest job, including request, optional result, and optional error."""
    job = _backtest_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Backtest job not found: {job_id}")
    return job


@router.post("/api/backtest/jobs")
def submit_backtest_job(req: BacktestRequest) -> dict[str, Any]:
    """Submit a backtest job and run it synchronously (status transitions to completed/failed)."""
    job = _record_backtest_job(req, status="running")
    try:
        result = _execute_backtest(req)
        job["status"] = "completed"
        job["result"] = result
        job["sharpe"] = result.get("sharpe_ratio")
        job["sortino"] = result.get("sortino_ratio")
        _backtest_store.insert(str(job["id"]), job)
        return job
    except HTTPException as e:
        job["status"] = "failed"
        job["error"] = str(e.detail)
        _backtest_store.insert(str(job["id"]), job)
        raise


@router.get("/api/backtest/parameter-search/jobs")
def list_parameter_search_jobs() -> dict[str, Any]:
    """List parameter-search jobs (newest first)."""
    jobs = [_parameter_search_job_list_item(j) for j in _param_search_store.list_jobs()]
    return {"jobs": jobs}


@router.get("/api/backtest/parameter-search/jobs/{job_id}")
def get_parameter_search_job(job_id: str) -> dict[str, Any]:
    """Get one parameter-search job with request/result/error."""
    job = _param_search_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Parameter-search job not found: {job_id}")
    return job


@router.post("/api/backtest/parameter-search/jobs")
def submit_parameter_search_job(req: ParameterSearchRequest) -> dict[str, Any]:
    """Submit a parameter search (grid/random) and run synchronously."""
    job = _record_parameter_search_job(req, status="running")
    try:
        return _run_parameter_search_job(req, job)
    except (HTTPException, ValueError, FileNotFoundError, NotADirectoryError) as e:
        detail = str(e.detail) if isinstance(e, HTTPException) else str(e)
        job["status"] = "failed"
        job["error"] = detail
        _param_search_store.insert(str(job["id"]), job)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=detail)


@router.post("/api/backtest")
def run_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Run backtest from ONNX + feature config; paths are server-local (relative to cwd or MENTAT_BASE_DIR).

    When run_monte_carlo is True, response includes optional monte_carlo: num_runs,
    pnl_percentiles (p5, p50, p95), sharpe_percentiles, confidence_interval_95 (wire-ready for Crank Control).
    """
    try:
        out = _execute_backtest(req)
    except HTTPException as e:
        _record_backtest_job(req, status="failed", error=str(e.detail))
        raise
    _record_backtest_job(req, status="completed", result=out)
    return out


@router.post("/api/ml/backtest")
def run_ml_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Alias for POST /api/backtest so Backtest Lab can use base path /api/ml."""
    return run_backtest(req)


@router.get("/api/ml/backtest/jobs")
def list_ml_backtest_jobs() -> dict[str, Any]:
    """Alias for GET /api/backtest/jobs so Backtest Lab can use /api/ml base path."""
    return list_backtest_jobs()


@router.get("/api/ml/backtest/jobs/compare")
def compare_ml_backtest_jobs(
    job_ids: str | None = Query(None, description="Comma-separated backtest job ids to compare. Default: newest jobs."),
    limit: int = Query(5, ge=1, le=50, description="Number of recent jobs to compare when job_ids is omitted."),
    include_equity: bool = Query(False, description="Include equity_curve/trade_pnls when present."),
) -> dict[str, Any]:
    """Alias for GET /api/backtest/jobs/compare."""
    return compare_backtest_jobs(job_ids=job_ids, limit=limit, include_equity=include_equity)


@router.get("/api/ml/backtest/jobs/{job_id}")
def get_ml_backtest_job(job_id: str) -> dict[str, Any]:
    """Alias for GET /api/backtest/jobs/{job_id} so Backtest Lab can use /api/ml base path."""
    return get_backtest_job(job_id)


@router.post("/api/ml/backtest/jobs")
def submit_ml_backtest_job(req: BacktestRequest) -> dict[str, Any]:
    """Alias for POST /api/backtest/jobs so Backtest Lab can use /api/ml base path."""
    return submit_backtest_job(req)


@router.get("/api/ml/backtest/parameter-search/jobs")
def list_ml_parameter_search_jobs() -> dict[str, Any]:
    """Alias for GET /api/backtest/parameter-search/jobs."""
    return list_parameter_search_jobs()


@router.get("/api/ml/backtest/parameter-search/jobs/{job_id}")
def get_ml_parameter_search_job(job_id: str) -> dict[str, Any]:
    """Alias for GET /api/backtest/parameter-search/jobs/{job_id}."""
    return get_parameter_search_job(job_id)


@router.post("/api/ml/backtest/parameter-search/jobs")
def submit_ml_parameter_search_job(req: ParameterSearchRequest) -> dict[str, Any]:
    """Alias for POST /api/backtest/parameter-search/jobs."""
    return submit_parameter_search_job(req)


@router.post("/api/backtest/copy-trading")
def backtest_copy_trading(req: CopyTradingBacktestRequest) -> dict[str, Any]:
    """Run a copy-trading portfolio backtest.

    Replays historical leader trade streams through the discovery ->
    portfolio -> rebalancing pipeline in simulation.
    """
    from mentat.backtest.copy_trading import (
        CopyTradingBacktestConfig,
        LeaderTradeStream,
        run_copy_trading_backtest,
    )

    streams = []
    for ls_data in req.leader_streams:
        streams.append(LeaderTradeStream(
            address=ls_data.get("address", "unknown"),
            venue=ls_data.get("venue", "polymarket"),
            trades=ls_data.get("trades", []),
            quality_score=ls_data.get("quality_score", 50.0),
            fee_rate=ls_data.get("fee_rate", 0.02),
            temporal_arb_class=ls_data.get("temporal_arb_class", "robust"),
        ))

    config = CopyTradingBacktestConfig(
        starting_equity=req.starting_equity,
        rebalance_every_n_trades=req.rebalance_every_n_trades,
        min_quality=req.min_quality,
        min_trades_per_leader=req.min_trades_per_leader,
        max_venue_pct=req.max_venue_pct,
        max_weight_per_leader=req.max_weight_per_leader,
        fee_adjusted=req.fee_adjusted,
        include_slippage=req.include_slippage,
        allocation_method=req.allocation_method,
        gate_rejection_rate=req.gate_rejection_rate,
        latency_decay_enabled=req.latency_decay_enabled,
        regime_sizing_enabled=req.regime_sizing_enabled,
        drawdown_throttle_enabled=req.drawdown_throttle_enabled,
        drawdown_threshold_pct=req.drawdown_threshold_pct,
        drawdown_floor_pct=req.drawdown_floor_pct,
        drawdown_max_pct=req.drawdown_max_pct,
    )

    result = run_copy_trading_backtest(streams, config)
    return result.to_dict()


@router.post("/api/backtest/regime-sizing")
def backtest_regime_sizing(body: dict[str, Any]) -> dict[str, Any]:
    """Analyze regime-aware position sizing for a set of trades."""
    from mentat.backtest.regime_sizing import RegimePositionSizer, RegimeSizingConfig

    config_data = body.get("config", {})
    config = RegimeSizingConfig(
        regime_multipliers=config_data.get("regime_multipliers", RegimeSizingConfig().regime_multipliers),
        drawdown_threshold_pct=config_data.get("drawdown_threshold_pct", 10.0),
        drawdown_max_pct=config_data.get("drawdown_max_pct", 25.0),
        use_per_regime_kelly=config_data.get("use_per_regime_kelly", False),
        kelly_fraction=config_data.get("kelly_fraction", 0.5),
        use_vol_forecast=config_data.get("use_vol_forecast", False),
    )

    sizer = RegimePositionSizer(config)

    # Simulate sizing on provided trades
    trades = body.get("trades", [])
    results = []
    equity = body.get("starting_equity", 100000.0)

    for trade in trades:
        regime = trade.get("regime", "normal")
        base_size = trade.get("base_size", 1.0)
        fill_price = trade.get("fill_price", 1.0)
        pnl = trade.get("pnl", 0.0)

        adjusted_size = sizer.compute_size(base_size, regime, equity, fill_price)
        results.append({
            "regime": regime,
            "base_size": base_size,
            "adjusted_size": round(adjusted_size, 6),
            "equity_before": round(equity, 2),
        })

        sizer.record_trade(regime, pnl)
        equity += pnl

    # Update Kelly
    per_regime_kelly = sizer.update_per_regime_kelly()

    return {
        "results": results,
        "final_equity": round(equity, 2),
        "sizing_summary": sizer.get_sizing_summary(),
        "per_regime_kelly": per_regime_kelly,
    }


@router.post("/api/backtest/walk-forward")
def backtest_walk_forward(body: dict[str, Any]) -> dict[str, Any]:
    """Run walk-forward optimization."""
    from mentat.backtest.walk_forward import run_walk_forward, WalkForwardConfig

    data_path = body.get("data_path")
    if not data_path:
        raise HTTPException(status_code=400, detail="data_path required")

    config_data = body.get("config", {})
    feature_names_param = body.get("feature_names")

    config = WalkForwardConfig(
        n_windows=config_data.get("n_windows", 5),
        window_mode=config_data.get("window_mode", "anchored"),
        train_ratio=config_data.get("train_ratio", 0.7),
        param_grid=config_data.get("param_grid", {}),
        scoring_metric=config_data.get("scoring_metric", "sharpe_ratio"),
        estimator=config_data.get("estimator", "logistic"),
    )

    # Load data
    base = _base_dir()
    path = _resolve_path(data_path, base)

    try:
        import pandas as pd
        df = pd.read_parquet(str(path))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to load data: {e}")

    # Resolve feature names
    if feature_names_param:
        fnames = feature_names_param
    else:
        from mentat.features.pipeline import resolve_feature_names
        fnames = resolve_feature_names(df)

    # Compute features if needed
    missing = [f for f in fnames if f not in df.columns]
    if missing:
        from mentat.features.pipeline import compute_features_batch
        df = compute_features_batch(df)

    # Compute labels if needed
    if "label" not in df.columns:
        from mentat.labeling import compute_forward_returns, label_direction
        df = compute_forward_returns(df)
        df = label_direction(df)

    result = run_walk_forward(df, fnames, config)
    return result


# ── Portfolio-Level Backtesting (M-PRD-117) ──

@router.post("/api/backtest/portfolio")
def backtest_portfolio(body: dict[str, Any]) -> dict[str, Any]:
    """Run portfolio-level backtest across multiple strategies."""
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig

    config_data = body.get("config", {})
    config = PortfolioBacktestConfig(
        allocation_method=config_data.get("allocation_method", "equal_weight"),
        rebalance_frequency=config_data.get("rebalance_frequency", 20),
        starting_equity=config_data.get("starting_equity", 100000.0),
        correlation_lookback=config_data.get("correlation_lookback", 60),
    )

    strategy_results = body.get("strategy_results", [])
    if not strategy_results:
        raise HTTPException(status_code=400, detail="strategy_results required")

    result = run_portfolio_backtest(strategy_results, config)
    return result
