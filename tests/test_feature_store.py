"""Tests for feature store (M-PRD-118)."""

from __future__ import annotations


def _make_store():
    """Create in-memory feature store."""
    from mentat.feature_store.db import FeatureStoreDB
    from mentat.feature_store.registry import FeatureRegistry
    from mentat.feature_store.retrieval import FeatureRetrieval
    db = FeatureStoreDB(":memory:")
    registry = FeatureRegistry(db)
    retrieval = FeatureRetrieval(db)
    return db, registry, retrieval


# ---------------------------------------------------------------------------
# 1. Register feature
# ---------------------------------------------------------------------------

def test_register_feature():
    """Register and retrieve a feature."""
    _, registry, _ = _make_store()
    result = registry.register_feature(name="spread", description="Bid-ask spread")
    assert "feature_id" in result
    feat = registry.get_feature("spread")
    assert feat is not None
    assert feat["name"] == "spread"


# ---------------------------------------------------------------------------
# 2. List features
# ---------------------------------------------------------------------------

def test_list_features():
    """List registered features."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f1")
    registry.register_feature(name="f2")
    features = registry.list_features()
    assert len(features) == 2


# ---------------------------------------------------------------------------
# 3. Deprecate feature
# ---------------------------------------------------------------------------

def test_deprecate_feature():
    """Deprecating a feature changes its status."""
    _, registry, _ = _make_store()
    registry.register_feature(name="old_feat")
    assert registry.deprecate_feature("old_feat") is True
    feat = registry.get_feature("old_feat")
    assert feat["status"] == "deprecated"


# ---------------------------------------------------------------------------
# 4. Feature sets
# ---------------------------------------------------------------------------

def test_feature_sets():
    """Create and list feature sets."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f1")
    registry.register_feature(name="f2")
    result = registry.create_feature_set("default", ["f1", "f2"], "Default feature set")
    assert "set_id" in result
    sets = registry.list_feature_sets()
    assert len(sets) == 1


# ---------------------------------------------------------------------------
# 5. Point-in-time retrieval (no look-ahead)
# ---------------------------------------------------------------------------

def test_point_in_time_no_lookahead():
    """Point-in-time query at t=250 returns t=200 values, not t=300."""
    db, registry, retrieval = _make_store()
    feat = registry.register_feature(name="price")
    fid = feat["feature_id"]

    # Store values at t=100, 200, 300
    retrieval.store_values(fid, "BTC", [(100, 50000.0), (200, 51000.0), (300, 52000.0)])

    # Query at t=250 should return t=200 value
    result = retrieval.get_point_in_time("BTC", ["price"], as_of_ms=250)
    assert result["price"] == 51000.0  # NOT 52000 from t=300


# ---------------------------------------------------------------------------
# 6. Range query
# ---------------------------------------------------------------------------

def test_range_query():
    """Range query returns values in time range."""
    db, registry, retrieval = _make_store()
    feat = registry.register_feature(name="vol")
    fid = feat["feature_id"]

    retrieval.store_values(fid, "ETH", [(100, 0.5), (200, 0.6), (300, 0.7)])

    result = retrieval.get_range("ETH", ["vol"], 150, 250)
    assert len(result) == 1
    assert result[0]["value"] == 0.6


# ---------------------------------------------------------------------------
# 7. Feature lineage
# ---------------------------------------------------------------------------

def test_feature_lineage():
    """Lineage records source and transformation."""
    db, registry, _ = _make_store()
    from mentat.feature_store.lineage import FeatureLineage
    lineage = FeatureLineage(db)

    feat = registry.register_feature(name="rsi")
    lineage.record_lineage(feat["feature_id"], "pipeline", transformation="compute_rsi()")
    entries = lineage.get_lineage(feat["feature_id"])
    assert len(entries) == 1
    assert entries[0]["transformation"] == "compute_rsi()"


# ---------------------------------------------------------------------------
# 8. Update feature
# ---------------------------------------------------------------------------

def test_update_feature():
    """Updating a feature bumps version and changes fields."""
    _, registry, _ = _make_store()
    registry.register_feature(name="spread", description="old desc")
    result = registry.update_feature("spread", description="new desc")
    assert result is True
    feat = registry.get_feature("spread")
    assert feat["description"] == "new desc"
    assert feat["version"] == 2


def test_update_feature_not_found():
    """Updating a non-existent feature returns False."""
    _, registry, _ = _make_store()
    assert registry.update_feature("nonexistent", description="x") is False


def test_update_feature_metadata():
    """Updating metadata is stored correctly."""
    _, registry, _ = _make_store()
    registry.register_feature(name="vol")
    registry.update_feature("vol", metadata={"source": "pipeline_v2"})
    feat = registry.get_feature("vol")
    assert feat["metadata"]["source"] == "pipeline_v2"


# ---------------------------------------------------------------------------
# 9. List features with status filter
# ---------------------------------------------------------------------------

def test_list_features_status_filter():
    """List features filtered by status."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f1")
    registry.register_feature(name="f2")
    registry.deprecate_feature("f2")
    active = registry.list_features(status="active")
    assert len(active) == 1
    assert active[0]["name"] == "f1"
    deprecated = registry.list_features(status="deprecated")
    assert len(deprecated) == 1
    assert deprecated[0]["name"] == "f2"


# ---------------------------------------------------------------------------
# 10. Get feature not found
# ---------------------------------------------------------------------------

def test_get_feature_not_found():
    """Getting a non-existent feature returns None."""
    _, registry, _ = _make_store()
    assert registry.get_feature("nonexistent") is None


# ---------------------------------------------------------------------------
# 11. Feature set retrieval
# ---------------------------------------------------------------------------

def test_get_feature_set():
    """Get a specific feature set by name."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f1")
    registry.create_feature_set("my_set", ["f1"])
    fs = registry.get_feature_set("my_set")
    assert fs is not None
    assert fs["name"] == "my_set"
    assert len(fs["feature_ids"]) == 1


def test_get_feature_set_not_found():
    """Getting a non-existent feature set returns None."""
    _, registry, _ = _make_store()
    assert registry.get_feature_set("nonexistent") is None


# ---------------------------------------------------------------------------
# 12. Feature set with missing features
# ---------------------------------------------------------------------------

def test_feature_set_skips_missing():
    """Feature set ignores feature names that don't exist."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f1")
    result = registry.create_feature_set("partial", ["f1", "missing_feat"])
    assert result["feature_count"] == 1  # only f1 resolved


# ---------------------------------------------------------------------------
# 13. Deprecate non-existent feature
# ---------------------------------------------------------------------------

def test_deprecate_nonexistent():
    """Deprecating non-existent feature returns False."""
    _, registry, _ = _make_store()
    assert registry.deprecate_feature("nope") is False


# ---------------------------------------------------------------------------
# 14. Seed defaults
# ---------------------------------------------------------------------------

def test_seed_defaults():
    """seed_defaults registers features from pipeline."""
    _, registry, _ = _make_store()
    count = registry.seed_defaults()
    assert count > 0
    features = registry.list_features()
    assert len(features) == count


def test_seed_defaults_idempotent():
    """seed_defaults doesn't duplicate on second call."""
    _, registry, _ = _make_store()
    count1 = registry.seed_defaults()
    count2 = registry.seed_defaults()
    assert count2 == 0  # All already exist
    assert len(registry.list_features()) == count1


# ---------------------------------------------------------------------------
# 15. Update feature — data_type and source
# ---------------------------------------------------------------------------

def test_update_feature_data_type():
    """Updating data_type field works."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f", data_type="float64")
    registry.update_feature("f", data_type="int32")
    feat = registry.get_feature("f")
    assert feat["data_type"] == "int32"


def test_update_feature_source():
    """Updating source field works."""
    _, registry, _ = _make_store()
    registry.register_feature(name="f", source="v1")
    registry.update_feature("f", source="v2")
    feat = registry.get_feature("f")
    assert feat["source"] == "v2"
