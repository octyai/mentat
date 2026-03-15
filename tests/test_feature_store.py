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
