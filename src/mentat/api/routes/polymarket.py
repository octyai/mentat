from __future__ import annotations

import json
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

import mentat.api.singletons as _singletons
from mentat.api.singletons import (
    _MONITOR_CONFIGS,
    _POLYMARKET_CACHE,
    _base_dir,
    _get_execution_db,
    _get_monitor_db,
    _get_reputation_db,
    _get_reputation_engine,
    _resolve_path,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["polymarket"])


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class PolymarketAnalyzeRequest(BaseModel):
    """Request to run full Polymarket edge analysis on leader trade data."""

    trade_data_path: str = Field(..., description="Path to leader trades CSV (timestamp, slug, avg_price, total_bought, realized_pnl, side)")
    strike: float | None = Field(None, description="Strike price for binary market (e.g. 50000 for BTC above 50k)")
    expiry_ts_ms: int | None = Field(None, description="Expiry timestamp in ms")
    fee_rate: float = Field(0.02, description="Taker fee rate")
    settlement_rule: str = Field("above", description="Settlement rule: 'above' or 'below'")
    spot_prices_path: str | None = Field(None, description="Path to spot price CSV (optional; synthesized from trades if missing)")
    leader_address: str | None = Field(None, description="Leader wallet address for cache key")
    starting_equity: float = Field(100_000, description="Starting equity for budget recommendations")


class PortfolioOptimizeRequest(BaseModel):
    """Request to optimize a multi-leader portfolio."""

    leader_addresses: list[str] = Field(..., description="Leader addresses to include (must be analyzed)")
    max_correlation: float = Field(0.7, description="Max pairwise correlation")
    min_quality: float = Field(50.0, description="Min quality score to include")
    max_family_pct: float = Field(0.50, description="Max allocation to any one family")
    budget_usd: float = Field(100_000.0, description="Total budget in USD")
    min_leaders: int = Field(5, description="Min leaders for SLSQP; equal-weight below")
    min_trades_per_leader: int = Field(20, description="Min trades to qualify")


class MonitorConfigureRequest(BaseModel):
    """Per-leader monitor threshold overrides."""

    edge_decay_threshold: float | None = None
    confidence_drop_threshold: float | None = None
    quality_drop_threshold: float | None = None
    max_inactive_hours: float | None = None
    trigger_mode: str | None = None


# ---------------------------------------------------------------------------
# Polymarket analysis endpoints
# ---------------------------------------------------------------------------


@router.post("/api/polymarket/analyze")
def polymarket_analyze(req: PolymarketAnalyzeRequest) -> dict[str, Any]:
    """Run full Polymarket edge analysis: fair value, edge, leader classification, temporal-arb, config recommendations, quality score.

    Returns all analysis results in a single response. Optionally caches by leader_address for GET endpoints.
    """
    from mentat.polymarket.bundle import build_polymarket_bundle

    base = _base_dir()
    trade_path = _resolve_path(req.trade_data_path, base)
    if not trade_path.is_file():
        raise HTTPException(status_code=404, detail=f"Trade data not found: {req.trade_data_path}")

    # Load spot data if provided
    spot_prices = None
    spot_timestamps = None
    if req.spot_prices_path:
        spot_path = _resolve_path(req.spot_prices_path, base)
        if spot_path.is_file():
            import pandas as pd
            spot_df = pd.read_csv(spot_path)
            spot_prices = spot_df["price"].values.tolist()
            spot_timestamps = spot_df["timestamp"].values.tolist()

    # Run analysis into a temp bundle directory, then read results
    with tempfile.TemporaryDirectory() as tmpdir:
        bundle_dir = Path(tmpdir) / "bundle"
        try:
            build_polymarket_bundle(
                trade_path, bundle_dir,
                strike=req.strike, expiry_ts_ms=req.expiry_ts_ms,
                fee_rate=req.fee_rate, settlement_rule=req.settlement_rule,
                spot_prices=spot_prices, spot_timestamps=spot_timestamps,
            )
        except Exception as e:
            logger.exception("Polymarket analysis failed")
            raise HTTPException(status_code=500, detail=f"Analysis failed: {e}")

        # Read all JSON artifacts from the bundle
        result: dict[str, Any] = {}
        for json_file in bundle_dir.glob("*.json"):
            if json_file.name == "bundle.json":
                continue
            try:
                result[json_file.stem] = json.loads(json_file.read_text())
            except (json.JSONDecodeError, OSError):
                pass

        # Read the report
        report_path = bundle_dir / "report.md"
        if report_path.is_file():
            result["report"] = report_path.read_text()

    # Cache by leader address for GET endpoints
    if req.leader_address:
        result["_leader_address"] = req.leader_address
        result["_analyzed_at"] = datetime.now(timezone.utc).isoformat()
        _POLYMARKET_CACHE[req.leader_address] = result

        # Update reputation as side effect
        try:
            quality = result.get("leader_quality", {})
            quality_score = quality.get("score", 50.0)

            regime = None
            try:
                from mentat.api.dragonfly_subscriber import get_crank_state_cache
                state_cache = get_crank_state_cache()
                if state_cache is not None:
                    regime_data = state_cache.get_regime()
                    if regime_data:
                        regime = regime_data.get("label", regime_data.get("regime"))
            except Exception:
                pass

            # Enrich with attribution data if available
            attribution_alpha = None
            execution_win_rate = None
            try:
                exec_db = _get_execution_db()
                attrs = exec_db.list_attributions(leader_address=req.leader_address, limit=50)
                if attrs:
                    # Normalize mean leader_alpha to 0-100 scale.
                    # leader_alpha is raw PnL-denominated; assume typical range -10 to +10,
                    # map to 0-100 via: 50 + mean_alpha * 5
                    mean_alpha = sum(float(a.get("leader_alpha", 0)) for a in attrs) / len(attrs)
                    attribution_alpha = max(0.0, min(100.0, 50.0 + mean_alpha * 5))
                    # Derive win rate from attribution realized_pnl (positive = win)
                    wins = sum(1 for a in attrs if float(a.get("realized_pnl", 0)) > 0)
                    execution_win_rate = wins / len(attrs)
            except Exception:
                pass

            engine = _get_reputation_engine()
            rep = engine.update(
                req.leader_address, quality_score, regime=regime,
                attribution_alpha=attribution_alpha,
                execution_win_rate=execution_win_rate,
            )

            try:
                rep_db = _get_reputation_db()
                rep_db.save(rep)
            except Exception:
                pass
        except Exception:
            logger.debug("reputation update skipped for %s", req.leader_address)

    return result


@router.get("/api/polymarket/leaders/{address}/diagnostics")
def polymarket_leader_diagnostics(address: str) -> dict[str, Any]:
    """Leader diagnostics for Crank Control copy-trading UI.

    Maps Mentat analysis to the CopyLeaderDiagnostics contract:
    temporalArbLikelihood, edgeSurvivalRate, driftExceedRate, confidence, etc.
    """
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")

    tarb = cached.get("temporal_arb", {})
    classification = cached.get("leader_classification", {})
    edge = cached.get("edge_summary", {})
    config_rec = cached.get("config_recommendation", {})
    quality = cached.get("leader_quality", {})
    account = cached.get("account_stats", {})

    # Map to CopyLeaderDiagnostics contract
    decay_at_2 = tarb.get("decay_at_2", 0)
    decay_at_5 = tarb.get("decay_at_5", 0)

    return {
        "address": address,
        "temporalArbLikelihood": round(decay_at_2, 4),
        "edgeSurvivalRate": round(1.0 - decay_at_5, 4),
        "driftExceedRate": round(config_rec.get("drift_tier", 0.02), 4),
        "medianDtMs": account.get("median_dt_ms", 0),
        "confidence": round(classification.get("primary_confidence", 0), 4),
        "generatedAt": cached.get("_analyzed_at", ""),
        "sampleSize": edge.get("n_trades", 0),
        "completeness": 1.0 if edge.get("n_trades", 0) >= 50 else round(edge.get("n_trades", 0) / 50, 2),
        "basis": f"polymarket_edge_{tarb.get('classification', 'unknown')}",
        # Extended fields from Mentat analysis
        "primaryFamily": classification.get("primary_family", "unknown"),
        "recommendation": classification.get("recommendation", "uncertain"),
        "leaderGrade": quality.get("grade", "N/A"),
        "leaderScore": quality.get("score", 0),
        "meanEdge": edge.get("mean_edge", 0),
        "favorablePct": edge.get("favorable_pct", 0),
        "winRate": account.get("win_rate", 0),
    }


@router.get("/api/polymarket/leaders/{address}/factors")
def polymarket_leader_factors(address: str) -> list[dict[str, Any]]:
    """Leader factor decomposition for Crank Control copy-trading UI.

    Maps Mentat classification scores to CopyLeaderFactor[] contract.
    """
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")

    classification = cached.get("leader_classification", {})
    quality = cached.get("leader_quality", {})
    scores = classification.get("scores", {})
    components = quality.get("components", {})

    factors: list[dict[str, Any]] = []

    # Strategy family scores as factors
    family_weights = {"directional": 0.3, "breakout": 0.2, "mean_reversion": 0.25, "barrier_range": 0.25}
    for family, score in scores.items():
        w = family_weights.get(family, 0.2)
        factors.append({
            "factor": family,
            "weight": round(w, 4),
            "contribution": round(score * w, 4),
        })

    # Quality components as factors
    quality_weights = {
        "edge_quality": 0.30,
        "classification_confidence": 0.20,
        "temporal_robustness": 0.20,
        "win_rate_quality": 0.15,
        "risk_profile": 0.15,
    }
    for comp, value in components.items():
        w = quality_weights.get(comp, 0.1)
        factors.append({
            "factor": f"quality_{comp}",
            "weight": round(w, 4),
            "contribution": round((value / 100.0) * w, 4),
        })

    return factors


@router.get("/api/polymarket/leaders/{address}/quality")
def polymarket_leader_quality(address: str) -> dict[str, Any]:
    """Leader quality score detail for Crank Control."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")
    return cached.get("leader_quality", {})


@router.get("/api/polymarket/leaders/{address}/config")
def polymarket_leader_config(address: str) -> dict[str, Any]:
    """Config recommendations for a specific leader."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")
    return cached.get("config_recommendation", {})


@router.get("/api/polymarket/leaders/{address}/report")
def polymarket_leader_report(address: str) -> dict[str, str]:
    """Full markdown report for a leader analysis."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")
    return {"report": cached.get("report", "")}


@router.get("/api/polymarket/leaders")
def polymarket_list_leaders() -> list[dict[str, Any]]:
    """List all analyzed leaders with summary scores."""
    leaders = []
    for addr, data in _POLYMARKET_CACHE.items():
        quality = data.get("leader_quality", {})
        edge = data.get("edge_summary", {})
        classification = data.get("leader_classification", {})
        leaders.append({
            "address": addr,
            "score": quality.get("score", 0),
            "grade": quality.get("grade", "N/A"),
            "recommendation": quality.get("recommendation", "N/A"),
            "primaryFamily": classification.get("primary_family", "unknown"),
            "meanEdge": edge.get("mean_edge", 0),
            "nTrades": edge.get("n_trades", 0),
            "analyzedAt": data.get("_analyzed_at", ""),
        })
    return sorted(leaders, key=lambda x: x.get("score", 0), reverse=True)


# ---------------------------------------------------------------------------
# Polymarket portfolio allocation
# ---------------------------------------------------------------------------


@router.post("/api/polymarket/portfolio/optimize")
def polymarket_portfolio_optimize(req: PortfolioOptimizeRequest) -> dict[str, Any]:
    """Optimize a multi-leader portfolio allocation.

    Uses cached analysis data for the specified leaders. Leaders must have been analyzed
    via POST /api/polymarket/analyze first.
    """
    from mentat.polymarket.portfolio import PortfolioConstraints, build_portfolio_bundle

    # Build sub-cache from requested addresses
    sub_cache: dict[str, dict[str, Any]] = {}
    missing = []
    for addr in req.leader_addresses:
        if addr in _POLYMARKET_CACHE:
            sub_cache[addr] = _POLYMARKET_CACHE[addr]
        else:
            missing.append(addr)

    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis cached for leaders: {', '.join(missing)}. Run POST /api/polymarket/analyze first.",
        )

    constraints = PortfolioConstraints(
        max_correlation=req.max_correlation,
        min_quality=req.min_quality,
        max_family_pct=req.max_family_pct,
        budget_usd=req.budget_usd,
        min_leaders=req.min_leaders,
        min_trades_per_leader=req.min_trades_per_leader,
    )

    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        allocation = build_portfolio_bundle(sub_cache, constraints, Path(tmpdir) / "portfolio")

    result = allocation.to_dict()
    now_iso = datetime.now(timezone.utc).isoformat()
    result["_optimized_at"] = now_iso

    # Build Crank-compatible ``allocations`` array (LeaderAllocationEntry schema)
    weights = result.get("weights", {})
    excluded = result.get("excluded", [])
    allocations = []
    for addr, weight in weights.items():
        allocations.append({
            "address": addr,
            "weight": weight,
            "expected_edge": result.get("expected_edge"),
            "excluded": addr in excluded,
        })
    for addr in excluded:
        if addr not in weights:
            allocations.append({
                "address": addr,
                "weight": 0.0,
                "expected_edge": None,
                "excluded": True,
            })
    result["allocations"] = allocations
    result["total_leaders"] = len(weights)
    result["generated_at"] = now_iso

    _singletons._PORTFOLIO_CURRENT = result
    return result


@router.get("/api/polymarket/portfolio/current")
def polymarket_portfolio_current() -> dict[str, Any]:
    """Get the most recently optimized portfolio allocation."""
    if _singletons._PORTFOLIO_CURRENT is None:
        raise HTTPException(status_code=404, detail="No portfolio optimized yet. Run POST /api/polymarket/portfolio/optimize first.")
    return _singletons._PORTFOLIO_CURRENT


# ---------------------------------------------------------------------------
# Polymarket live drift monitor
# ---------------------------------------------------------------------------


@router.get("/api/polymarket/monitors")
def polymarket_list_monitors() -> list[dict[str, Any]]:
    """List all monitored leaders with their status."""
    db = _get_monitor_db()
    monitors = []
    for addr in _POLYMARKET_CACHE:
        meta = db.get_analysis_meta(addr)
        alerts = db.get_alerts(address=addr, limit=5)
        config = _MONITOR_CONFIGS.get(addr, {})
        monitors.append({
            "address": addr,
            "last_analyzed_at": meta.get("last_analyzed_at") if meta else None,
            "primary_family": meta.get("primary_family") if meta else None,
            "recent_alerts": len(alerts),
            "config_overrides": config,
        })
    return monitors


@router.post("/api/polymarket/monitors/{address}/configure")
def polymarket_configure_monitor(address: str, req: MonitorConfigureRequest) -> dict[str, Any]:
    """Set per-leader monitoring thresholds."""
    overrides = {k: v for k, v in req.model_dump().items() if v is not None}
    _MONITOR_CONFIGS[address] = overrides
    return {"address": address, "config": overrides}


@router.get("/api/polymarket/alerts")
def polymarket_list_alerts(
    address: str | None = Query(None),
    since: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """List monitoring alerts, optionally filtered."""
    db = _get_monitor_db()
    return db.get_alerts(address=address, since=since, limit=limit)


# ---------------------------------------------------------------------------
# Polymarket leader reputation
# ---------------------------------------------------------------------------


@router.get("/api/polymarket/leaders/{address}/reputation")
def polymarket_leader_reputation(address: str) -> dict[str, Any]:
    """Current reputation score with history for a leader."""
    engine = _get_reputation_engine()
    rep = engine.get(address)
    if rep is None:
        raise HTTPException(
            status_code=404,
            detail=f"No reputation tracked for leader {address}. Run POST /api/polymarket/analyze first.",
        )
    result = rep.to_dict()

    # Staleness warning: flag scores not updated within 48 hours
    try:
        from datetime import datetime, timezone
        last = datetime.fromisoformat(rep.last_updated)
        age_hours = (datetime.now(timezone.utc) - last).total_seconds() / 3600
        if age_hours > 48:
            result["stale"] = True
            result["stale_hours"] = round(age_hours, 1)
    except Exception:
        pass

    return result


@router.get("/api/polymarket/leaders/reputation")
def polymarket_list_reputations(
    sort_by: str = Query("reputation_score", description="Sort field: reputation_score or trend_slope"),
) -> list[dict[str, Any]]:
    """All leaders with reputation scores, sorted by score or trend."""
    engine = _get_reputation_engine()
    all_reps = engine.list_all()

    from datetime import datetime, timezone as _tz
    _now_utc = datetime.now(_tz.utc)

    results = []
    for rep in all_reps:
        d = rep.to_dict()
        # Omit full history in list view for performance
        d.pop("history", None)
        # Staleness warning: flag scores not updated within 48 hours
        try:
            last = datetime.fromisoformat(rep.last_updated)
            age_hours = (_now_utc - last).total_seconds() / 3600
            if age_hours > 48:
                d["stale"] = True
                d["stale_hours"] = round(age_hours, 1)
        except Exception:
            pass
        results.append(d)

    if sort_by == "trend_slope":
        results.sort(key=lambda x: x.get("trend_slope", 0), reverse=True)
    else:
        results.sort(key=lambda x: x.get("reputation_score", 0), reverse=True)

    return results


@router.post("/api/polymarket/leaders/{address}/reputation/update")
def polymarket_update_reputation(address: str) -> dict[str, Any]:
    """Force reputation update from latest cached analysis."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.",
        )

    quality = cached.get("leader_quality", {})
    quality_score = quality.get("score", 50.0)

    # Get regime from Dragonfly if available
    regime = None
    try:
        from mentat.api.dragonfly_subscriber import get_crank_state_cache
        cache = get_crank_state_cache()
        if cache is not None:
            regime_data = cache.get_regime()
            if regime_data:
                regime = regime_data.get("label", regime_data.get("regime"))
    except Exception:
        pass

    # Enrich with attribution data if available
    attribution_alpha = None
    execution_win_rate = None
    try:
        exec_db = _get_execution_db()
        attrs = exec_db.list_attributions(leader_address=address, limit=50)
        if attrs:
            # Normalize mean leader_alpha to 0-100 scale.
            # leader_alpha is raw PnL-denominated; assume typical range -10 to +10,
            # map to 0-100 via: 50 + mean_alpha * 5
            mean_alpha = sum(float(a.get("leader_alpha", 0)) for a in attrs) / len(attrs)
            attribution_alpha = max(0.0, min(100.0, 50.0 + mean_alpha * 5))
            # Derive win rate from attribution realized_pnl (positive = win)
            wins = sum(1 for a in attrs if float(a.get("realized_pnl", 0)) > 0)
            execution_win_rate = wins / len(attrs)
    except Exception:
        pass

    engine = _get_reputation_engine()
    rep = engine.update(
        address, quality_score, regime=regime,
        attribution_alpha=attribution_alpha,
        execution_win_rate=execution_win_rate,
    )

    # Persist
    try:
        db = _get_reputation_db()
        db.save(rep)
    except Exception:
        logger.warning("failed to persist reputation for %s", address)

    return rep.to_dict()


@router.post("/api/polymarket/monitors/{address}/check")
def polymarket_monitor_check(address: str) -> list[dict[str, Any]]:
    """Manually trigger a monitor check for a leader."""
    from mentat.polymarket.monitor import MonitorConfig, run_monitor_check

    db = _get_monitor_db()

    # Build config from defaults + per-leader overrides
    overrides = _MONITOR_CONFIGS.get(address, {})
    config = MonitorConfig(**overrides)

    alerts = run_monitor_check(address, db, _POLYMARKET_CACHE, config)
    return [a.to_dict() for a in alerts]
