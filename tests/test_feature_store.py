"""Tests for feature store (M-PRD-118)."""

from __future__ import annotations

import json
import threading
from typing import Any


# ---------------------------------------------------------------------------
# Stateful mock backend for FeatureStoreDB tests
# ---------------------------------------------------------------------------


class _FSMockBackend:
    """In-memory mock DatabaseBackend that handles feature store SQL patterns."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        # feature_definitions keyed by feature_id
        self._features: dict[str, dict[str, Any]] = {}
        # feature_sets keyed by set_id
        self._feature_sets: dict[str, dict[str, Any]] = {}
        # feature_values: list of dicts
        self._values: list[dict[str, Any]] = []
        # lineage: list of dicts
        self._lineage: list[dict[str, Any]] = []

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Write operations — INSERT, UPDATE, DELETE."""
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # feature_definitions INSERT
            if "feature_definitions" in s and s.startswith("insert"):
                (feature_id, name, description, data_type, source, now1, now2, metadata_json) = params
                self._features[feature_id] = {
                    "feature_id": feature_id, "name": name, "version": 1,
                    "description": description, "data_type": data_type,
                    "source": source, "status": "active",
                    "created_at": now1, "updated_at": now2,
                    "metadata_json": metadata_json,
                }
                return 1

            # feature_definitions UPDATE
            if "feature_definitions" in s and "update" in s and "where name" in s:
                name = params[-1]
                feat = next((f for f in self._features.values() if f["name"] == name), None)
                if feat is None:
                    return 0
                # parse SET clause from sql: extract field=value pairs
                # Simplest: apply params positionally to the fields in the SET clause
                # Extract SET portion between SET and WHERE
                import re
                set_part = re.search(r"set (.+?) where", s)
                if set_part:
                    set_str = set_part.group(1)
                    fields = [f.strip() for f in set_str.split(",")]
                    p_list = list(params[:-1])  # last param is the WHERE name
                    p_idx = 0
                    for field in fields:
                        if "version=version+1" in field:
                            feat["version"] = feat.get("version", 1) + 1
                        elif "updated_at=%s" in field and p_idx < len(p_list):
                            feat["updated_at"] = p_list[p_idx]; p_idx += 1
                        elif "=%s" in field and p_idx < len(p_list):
                            col = field.split("=")[0].strip()
                            feat[col] = p_list[p_idx]; p_idx += 1
                return 1

            # feature_sets INSERT
            if "feature_sets" in s and s.startswith("insert"):
                (set_id, name, description, feature_ids_json, now1, now2) = params
                self._feature_sets[set_id] = {
                    "set_id": set_id, "name": name, "description": description,
                    "feature_ids_json": feature_ids_json,
                    "created_at": now1, "updated_at": now2,
                }
                return 1

            # feature_values INSERT
            if "feature_values" in s and s.startswith("insert"):
                (feature_id, entity_id, timestamp_ms, value) = params
                self._values.append({
                    "feature_id": feature_id, "entity_id": entity_id,
                    "timestamp_ms": timestamp_ms, "value": value,
                })
                return 1

            # feature_lineage INSERT
            if "feature_lineage" in s and s.startswith("insert"):
                (lineage_id, feature_id, source_type, source_id, transformation, created_at) = params
                self._lineage.append({
                    "lineage_id": lineage_id, "feature_id": feature_id,
                    "source_type": source_type, "source_id": source_id,
                    "transformation": transformation, "created_at": created_at,
                })
                return 1

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        """Read operations — SELECT."""
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # feature_definitions by name
            if "feature_definitions" in s and "where name=%s" in s:
                name = params[0]
                rows = [dict(f) for f in self._features.values() if f["name"] == name]
                return rows

            # feature_definitions by status
            if "feature_definitions" in s and "where status=%s" in s:
                status = params[0]
                limit = params[1] if len(params) > 1 else 1000
                rows = sorted(
                    [dict(f) for f in self._features.values() if f["status"] == status],
                    key=lambda r: r["name"],
                )
                return rows[:limit]

            # feature_definitions all
            if "feature_definitions" in s and "order by name" in s:
                limit = params[0] if len(params) > 0 else 1000
                rows = sorted([dict(f) for f in self._features.values()], key=lambda r: r["name"])
                return rows[:limit]

            # feature_sets by name
            if "feature_sets" in s and "where name=%s" in s:
                name = params[0]
                rows = [dict(fs) for fs in self._feature_sets.values() if fs["name"] == name]
                return rows

            # feature_sets all
            if "feature_sets" in s and "order by name" in s:
                rows = sorted([dict(fs) for fs in self._feature_sets.values()], key=lambda r: r["name"])
                return rows

            # feature_values JOIN for point-in-time retrieval
            if "feature_values" in s and "join feature_definitions" in s and "limit 1" in s:
                entity_id, fname, as_of_ms = params
                feat = next((f for f in self._features.values() if f["name"] == fname), None)
                if feat is None:
                    return []
                fid = feat["feature_id"]
                candidates = [
                    v for v in self._values
                    if v["feature_id"] == fid and v["entity_id"] == entity_id
                    and v["timestamp_ms"] <= as_of_ms
                ]
                candidates.sort(key=lambda v: v["timestamp_ms"], reverse=True)
                return [{"value": candidates[0]["value"]}] if candidates else []

            # feature_values JOIN for range retrieval
            if "feature_values" in s and "join feature_definitions" in s and "between" in s:
                entity_id, fname, start_ms, end_ms = params
                feat = next((f for f in self._features.values() if f["name"] == fname), None)
                if feat is None:
                    return []
                fid = feat["feature_id"]
                rows = [
                    {"timestamp_ms": v["timestamp_ms"], "value": v["value"]}
                    for v in self._values
                    if v["feature_id"] == fid and v["entity_id"] == entity_id
                    and start_ms <= v["timestamp_ms"] <= end_ms
                ]
                rows.sort(key=lambda r: r["timestamp_ms"])
                return rows

            # feature_lineage by feature_id
            if "feature_lineage" in s and "where feature_id" in s:
                fid = params[0]
                rows = [dict(r) for r in self._lineage if r["feature_id"] == fid]
                rows.sort(key=lambda r: r["created_at"])
                return rows

        return []

    def close(self) -> None:
        self._closed = True


def _make_store():
    """Create in-memory feature store."""
    from mentat.feature_store.db import FeatureStoreDB
    from mentat.feature_store.registry import FeatureRegistry
    from mentat.feature_store.retrieval import FeatureRetrieval
    backend = _FSMockBackend()
    db = FeatureStoreDB(backend)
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
