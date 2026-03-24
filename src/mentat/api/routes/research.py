from __future__ import annotations

import logging
import re
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from mentat.api.singletons import (
    _get_execution_db,
    _get_feature_registry,
    _get_feature_store_db,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["research"])

_SAFE_RESEARCH_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

_research_registries_initialized = False


def _validate_research_name(name: str) -> str:
    """Validate research analysis/indexer name."""
    if not _SAFE_RESEARCH_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail=f"Invalid research name: {name!r}")
    return name


def _ensure_research_registries() -> None:
    """Lazy-init research analysis and indexer registries."""
    global _research_registries_initialized
    if _research_registries_initialized:
        return
    try:
        from mentat.research.analysis.registry import discover_and_register
        discover_and_register()
    except ImportError:
        logger.debug("research analysis registry not available (research deps not installed)")
    _research_registries_initialized = True


@router.get("/api/research/analyses")
def research_list_analyses() -> list[dict[str, str]]:
    """List all registered research analyses."""
    _ensure_research_registries()
    from mentat.research.analysis.registry import list_analyses
    return list_analyses()


@router.post("/api/research/analyses/{name}/run")
def research_run_analysis(name: str) -> dict[str, Any]:
    """Run a research analysis by name. Returns metadata and row count."""
    _validate_research_name(name)
    _ensure_research_registries()

    from mentat.research.analysis.registry import get_analysis

    try:
        analysis = get_analysis(name)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))

    start = time.monotonic()
    try:
        output = analysis.run()
        duration = time.monotonic() - start

        try:
            from mentat.api.prometheus import RESEARCH_ANALYSIS_DURATION, RESEARCH_ANALYSIS_TOTAL
            RESEARCH_ANALYSIS_DURATION.labels(analysis_name=name).observe(duration)
            RESEARCH_ANALYSIS_TOTAL.labels(analysis_name=name, status="ok").inc()
        except Exception:
            pass

        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_ANALYSIS_COMPLETED, {
                    "analysis_name": name,
                    "duration_seconds": round(duration, 3),
                    "rows": len(output.data) if output.data is not None else 0,
                })
        except Exception:
            pass

        result: dict[str, Any] = {
            "analysis": name,
            "status": "ok",
            "duration_seconds": round(duration, 3),
        }
        if output.metadata is not None:
            result["metadata"] = output.metadata
        if output.data is not None:
            result["rows"] = len(output.data)
            result["columns"] = list(output.data.columns)
        if output.chart is not None:
            result["chart"] = output.chart.to_dict()

        # Publish features to the feature store if available
        try:
            from mentat.research.feature_bridge import publish_analysis_features
            registry = _get_feature_registry()
            from mentat.feature_store.retrieval import FeatureRetrieval
            from mentat.feature_store.lineage import FeatureLineage
            db = _get_feature_store_db()
            retrieval = FeatureRetrieval(db)
            lineage_tracker = FeatureLineage(db)
            feat_result = publish_analysis_features(
                analysis_name=name,
                output=output,
                registry=registry,
                retrieval=retrieval,
                lineage=lineage_tracker,
            )
            if feat_result["published"] > 0:
                result["features_published"] = feat_result["published"]
        except Exception as feat_err:
            logger.debug("feature bridge publish failed for %s: %s", name, feat_err)

        # Update calibration curve cache if applicable
        try:
            from mentat.research.calibration_bridge import CalibrationCurve, set_calibration_curve
            if name == "polymarket_win_rate_by_price":
                curve = CalibrationCurve.from_analysis_output(output, "polymarket")
                if curve is not None:
                    set_calibration_curve("polymarket", curve)
                    result["calibration_updated"] = True
            elif name == "win_rate_by_price":
                curve = CalibrationCurve.from_analysis_output(output, "kalshi")
                if curve is not None:
                    set_calibration_curve("kalshi", curve)
                    result["calibration_updated"] = True
        except Exception as cal_err:
            logger.debug("calibration bridge update failed for %s: %s", name, cal_err)

        return result
    except Exception as e:
        duration = time.monotonic() - start
        try:
            from mentat.api.prometheus import RESEARCH_ANALYSIS_DURATION, RESEARCH_ANALYSIS_TOTAL
            RESEARCH_ANALYSIS_DURATION.labels(analysis_name=name).observe(duration)
            RESEARCH_ANALYSIS_TOTAL.labels(analysis_name=name, status="error").inc()
        except Exception:
            pass
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_ANALYSIS_FAILED, {
                    "analysis_name": name,
                    "error": str(e),
                    "duration_seconds": round(duration, 3),
                })
        except Exception:
            pass
        logger.warning("research analysis %s failed: %s", name, e)
        raise HTTPException(status_code=500, detail=f"Analysis failed: {e}")


@router.get("/api/research/indexers")
def research_list_indexers() -> list[dict[str, str]]:
    """List all registered research indexers."""
    _ensure_research_registries()
    try:
        from mentat.research.indexers.registry import list_indexers
        return list_indexers()
    except ImportError:
        return []


@router.post("/api/research/indexers/{name}/run")
def research_run_indexer(name: str) -> dict[str, Any]:
    """Run a research indexer by name."""
    _validate_research_name(name)
    _ensure_research_registries()

    try:
        from mentat.research.indexers.registry import get_indexer
    except ImportError:
        raise HTTPException(status_code=404, detail="Research indexers not available (missing dependencies)")

    try:
        indexer = get_indexer(name)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))

    start = time.monotonic()
    try:
        indexer.run()
        duration = time.monotonic() - start

        try:
            from mentat.api.prometheus import RESEARCH_INDEXER_DURATION, RESEARCH_INDEXER_TOTAL
            RESEARCH_INDEXER_DURATION.labels(indexer_name=name).observe(duration)
            RESEARCH_INDEXER_TOTAL.labels(indexer_name=name, status="ok").inc()
        except Exception:
            pass

        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_INDEXER_COMPLETED, {
                    "indexer_name": name,
                    "duration_seconds": round(duration, 3),
                })
        except Exception:
            pass

        return {
            "indexer": name,
            "status": "ok",
            "duration_seconds": round(duration, 3),
        }
    except Exception as e:
        duration = time.monotonic() - start
        try:
            from mentat.api.prometheus import RESEARCH_INDEXER_DURATION, RESEARCH_INDEXER_TOTAL
            RESEARCH_INDEXER_DURATION.labels(indexer_name=name).observe(duration)
            RESEARCH_INDEXER_TOTAL.labels(indexer_name=name, status="error").inc()
        except Exception:
            pass
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_INDEXER_FAILED, {
                    "indexer_name": name,
                    "error": str(e),
                    "duration_seconds": round(duration, 3),
                })
        except Exception:
            pass
        logger.warning("research indexer %s failed: %s", name, e)
        raise HTTPException(status_code=500, detail=f"Indexer failed: {e}")


@router.get("/api/research/calibration/{venue}")
def research_calibration(
    venue: str,
    price: float = Query(..., ge=1, le=99, description="Market price in cents"),
    blend_weight: float = Query(0.3, ge=0.0, le=1.0),
) -> dict[str, Any]:
    """Get calibration-adjusted probability for a market price.

    Uses empirical win-rate data from research analyses. Returns the raw
    market probability if no calibration data is available for the venue.
    """
    from mentat.research.calibration_bridge import adjust_fair_probability, get_calibration_curve

    curve = get_calibration_curve(venue)
    if curve is None:
        return {
            "venue": venue,
            "market_price_cents": price,
            "market_probability": price / 100.0,
            "adjusted_probability": None,
            "calibration_available": False,
        }

    adjusted = adjust_fair_probability(venue, price, blend_weight)
    bias = curve.calibration_bias_at(price)

    return {
        "venue": venue,
        "market_price_cents": price,
        "market_probability": price / 100.0,
        "adjusted_probability": round(adjusted, 6) if adjusted is not None else None,
        "calibration_bias_pp": round(bias, 4),
        "blend_weight": blend_weight,
        "calibration_available": True,
        "calibration_stats": curve.to_dict(),
    }


@router.get("/api/research/features")
def research_features_list() -> dict[str, Any]:
    """List all research-derived features and their specs."""
    from mentat.research.feature_bridge import RESEARCH_FEATURE_SPECS

    features = []
    for analysis_name, specs in RESEARCH_FEATURE_SPECS.items():
        for spec in specs:
            features.append({
                "name": spec.name,
                "description": spec.description,
                "analysis": analysis_name,
                "entity_id": spec.entity_id,
                "extractor": spec.extractor,
            })
    return {"features": features, "count": len(features)}


@router.post("/api/research/features/register")
def research_features_register() -> dict[str, Any]:
    """Register all research-derived features in the feature store.

    Idempotent — skips features that already exist.
    """
    from mentat.research.feature_bridge import register_research_features, create_research_feature_set

    registry = _get_feature_registry()
    count = register_research_features(registry)
    feature_set = create_research_feature_set(registry)

    return {
        "registered": count,
        "feature_set": feature_set,
    }


@router.get("/api/research/fee-accuracy")
def research_fee_accuracy(
    leader_address: str | None = Query(None, description="Filter by leader"),
    limit: int = Query(1000, ge=1, le=50000),
) -> dict[str, Any]:
    """Compare estimated fees against on-chain ground truth.

    Requires blockchain trade data from the research indexer. Returns
    accuracy metrics showing how well Crank's fee estimates match
    the actual on-chain fees.
    """
    db = _get_execution_db()
    rows = db.list_attributions(leader_address=leader_address, limit=limit)
    if not rows:
        return {"error": "No attribution data found", "n_matched": 0}

    # Get execution records with fees
    trades = []
    for r in rows:
        tid = r.get("trade_id", "")
        execution = db.get_execution(tid)
        if execution is not None:
            trades.append(execution)

    if not trades:
        return {"error": "No execution records found", "n_matched": 0}

    # Load blockchain trades (best-effort)
    try:
        from mentat.research.attribution_bridge import compute_fee_accuracy

        # Try to load blockchain normalized trades from the research storage
        blockchain_trades: list[Any] = []
        try:
            from mentat.research.common.storage import ParquetStorage
            import os
            data_dir = os.environ.get("MENTAT_RESEARCH_DATA_DIR", "data/research")
            storage = ParquetStorage(data_dir)
            # Read blockchain trades if available
            from mentat.research.adapters.normalize import normalize_blockchain_trades
            from mentat.research.indexers.polymarket.models import BlockchainTrade
            raw_df = storage.read("polymarket/blockchain_trades")
            if raw_df is not None and not raw_df.empty:
                bt_models = [BlockchainTrade(**row) for row in raw_df.to_dict("records")]
                blockchain_trades = normalize_blockchain_trades(bt_models)
        except Exception:
            pass

        metrics = compute_fee_accuracy(trades, blockchain_trades)
        return metrics

    except ImportError:
        return {"error": "Research module not available", "n_matched": 0}
