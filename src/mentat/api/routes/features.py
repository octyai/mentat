from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from mentat.api.singletons import (
    _get_feature_cache,
    _get_feature_registry,
    _get_feature_store_db,
    _get_serving_metrics,
    _get_streaming_engine,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["features"])


@router.get("/api/features/registry")
def features_registry_list(
    status: str | None = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
) -> dict[str, Any]:
    """List registered features."""
    registry = _get_feature_registry()
    features = registry.list_features(status=status, limit=limit)
    return {"features": features, "count": len(features)}


@router.post("/api/features/registry")
def features_registry_register(body: dict[str, Any]) -> dict[str, Any]:
    """Register a new feature."""
    registry = _get_feature_registry()
    name = body.get("name", "")
    if not name:
        raise HTTPException(status_code=400, detail="name required")
    result = registry.register_feature(
        name=name,
        description=body.get("description", ""),
        data_type=body.get("data_type", "float64"),
        source=body.get("source", ""),
        metadata=body.get("metadata"),
    )
    return result


@router.get("/api/features/registry/{name}")
def features_registry_get(name: str) -> dict[str, Any]:
    """Get a feature definition by name."""
    registry = _get_feature_registry()
    feat = registry.get_feature(name)
    if feat is None:
        raise HTTPException(status_code=404, detail=f"Feature '{name}' not found")
    return feat


@router.post("/api/features/registry/seed")
def features_registry_seed() -> dict[str, Any]:
    """Seed default features from FEATURE_NAMES."""
    registry = _get_feature_registry()
    count = registry.seed_defaults()
    return {"seeded": count}


@router.get("/api/features/sets")
def features_sets_list() -> dict[str, Any]:
    """List feature sets."""
    registry = _get_feature_registry()
    sets = registry.list_feature_sets()
    return {"feature_sets": sets, "count": len(sets)}


@router.post("/api/features/sets")
def features_sets_create(body: dict[str, Any]) -> dict[str, Any]:
    """Create a feature set."""
    registry = _get_feature_registry()
    name = body.get("name", "")
    if not name:
        raise HTTPException(status_code=400, detail="name required")
    result = registry.create_feature_set(
        name=name,
        feature_names=body.get("feature_names", []),
        description=body.get("description", ""),
    )
    return result


@router.post("/api/features/values")
def features_values_store(body: dict[str, Any]) -> dict[str, Any]:
    """Store feature values."""
    db = _get_feature_store_db()
    from mentat.feature_store.retrieval import FeatureRetrieval
    retrieval = FeatureRetrieval(db)

    feature_id = body.get("feature_id", "")
    entity_id = body.get("entity_id", "")
    values = body.get("values", [])  # list of [timestamp_ms, value]

    if not feature_id or not entity_id or not values:
        raise HTTPException(status_code=400, detail="feature_id, entity_id, and values required")

    count = retrieval.store_values(feature_id, entity_id, [(v[0], v[1]) for v in values])
    return {"stored": count}


@router.get("/api/features/values")
def features_values_query(
    entity_id: str = Query(...),
    feature_names: str = Query(""),
    as_of_ms: int | None = Query(None),
    start_ms: int | None = Query(None),
    end_ms: int | None = Query(None),
) -> dict[str, Any]:
    """Query feature values (point-in-time or range)."""
    db = _get_feature_store_db()
    from mentat.feature_store.retrieval import FeatureRetrieval
    retrieval = FeatureRetrieval(db)

    names = [n.strip() for n in feature_names.split(",") if n.strip()]

    if as_of_ms is not None:
        pit_result = retrieval.get_point_in_time(entity_id, names, as_of_ms)
        return {"entity_id": entity_id, "as_of_ms": as_of_ms, "values": pit_result}
    elif start_ms is not None and end_ms is not None:
        range_result = retrieval.get_range(entity_id, names, start_ms, end_ms)
        return {"entity_id": entity_id, "values": range_result}
    else:
        raise HTTPException(status_code=400, detail="Provide as_of_ms or start_ms+end_ms")


@router.post("/api/features/ingest")
def features_ingest(body: dict[str, Any]) -> dict[str, Any]:
    """Ingest a market snapshot and compute features."""
    engine = _get_streaming_engine()
    entity_id = body.get("entity_id", "")
    snapshot = body.get("snapshot", {})
    if not entity_id:
        raise HTTPException(status_code=400, detail="entity_id required")
    features = engine.ingest(entity_id, snapshot)
    return {
        "entity_id": entity_id,
        "features": features,
        "computed": features is not None,
    }


@router.get("/api/features/engine/status")
def features_engine_status() -> dict[str, Any]:
    """Get streaming feature engine status."""
    engine = _get_streaming_engine()
    return engine.get_status()


@router.get("/api/features/latest/{entity_id}")
def features_latest(
    entity_id: str,
    model_name: str | None = Query(None),
) -> dict[str, Any]:
    """Get latest features for an entity. Cache -> streaming engine -> DB fallback."""
    start = time.monotonic()
    cache = _get_feature_cache()
    metrics = _get_serving_metrics()

    cache_key = f"latest:{entity_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        latency_ms = (time.monotonic() - start) * 1000
        metrics.record_request(latency_ms, cache_hit=True, contract_valid=True)
        return {"entity_id": entity_id, "features": cached, "source": "cache"}

    # Try streaming engine
    features: dict[str, float | None] | None = None
    try:
        engine = _get_streaming_engine()
        eng = engine.get_engine(entity_id)
        if eng.get_buffer_size(entity_id) > 0:
            features = eng._compute_features(entity_id)
    except Exception:
        pass

    source = "streaming" if features else "none"

    # Merge research features from feature store (Phase 18C).
    try:
        from mentat.polymarket.research_context import get_research_context
        research = get_research_context(entity_id)
        if research:
            merged = {f"research.{entity_id}.{k}": v for k, v in research.items()}
            if features is None:
                features = merged
                source = "research"
            else:
                features.update(merged)
                source = f"{source}+research"
    except Exception:
        pass

    if features:
        cache.put(cache_key, features)

    latency_ms = (time.monotonic() - start) * 1000
    metrics.record_request(latency_ms, cache_hit=False, contract_valid=True)

    return {
        "entity_id": entity_id,
        "features": features,
        "source": source,
    }


@router.get("/api/features/historical")
def features_historical(
    entity_id: str = Query(...),
    feature_names: str = Query(""),
    as_of_ms: int | None = Query(None),
    start_ms: int | None = Query(None),
    end_ms: int | None = Query(None),
) -> dict[str, Any]:
    """Get historical features (point-in-time or range)."""
    db = _get_feature_store_db()
    from mentat.feature_store.retrieval import FeatureRetrieval
    retrieval = FeatureRetrieval(db)

    names = [n.strip() for n in feature_names.split(",") if n.strip()]

    if as_of_ms is not None:
        pit_result = retrieval.get_point_in_time(entity_id, names, as_of_ms)
        return {"entity_id": entity_id, "as_of_ms": as_of_ms, "values": pit_result, "mode": "point_in_time"}
    elif start_ms is not None and end_ms is not None:
        range_result = retrieval.get_range(entity_id, names, start_ms, end_ms)
        return {"entity_id": entity_id, "values": range_result, "mode": "range"}
    else:
        raise HTTPException(status_code=400, detail="Provide as_of_ms or start_ms+end_ms")


@router.get("/api/features/serving/metrics")
def features_serving_metrics() -> dict[str, Any]:
    """Get feature serving performance metrics."""
    metrics = _get_serving_metrics()
    cache = _get_feature_cache()
    return {
        "serving": metrics.get_metrics(),
        "cache": cache.stats,
    }
