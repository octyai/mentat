"""Tests for feature serving API (M-PRD-120)."""

from __future__ import annotations


def test_feature_cache():
    from mentat.feature_store.cache import FeatureCache
    cache = FeatureCache(max_size=3, ttl_seconds=10.0)
    cache.put("a", {"x": 1})
    assert cache.get("a") == {"x": 1}
    assert cache.get("b") is None
    stats = cache.stats
    assert stats["hits"] == 1
    assert stats["misses"] == 1


def test_feature_cache_lru():
    from mentat.feature_store.cache import FeatureCache
    cache = FeatureCache(max_size=2, ttl_seconds=10.0)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("c", 3)  # Should evict "a"
    assert cache.get("a") is None
    assert cache.get("b") == 2
    assert cache.get("c") == 3


def test_contract_validator():
    from mentat.feature_store.contract import FeatureContractValidator
    validator = FeatureContractValidator()
    validator.register_config("model1", {"feature_names": ["f1", "f2", "f3"]})

    # Valid
    result = validator.validate("model1", {"f1": 1.0, "f2": 2.0, "f3": 3.0})
    assert result["valid"] is True

    # Missing feature
    result = validator.validate("model1", {"f1": 1.0, "f2": 2.0})
    assert result["valid"] is False


def test_normalizer():
    from mentat.feature_store.normalization import FeatureNormalizer
    norm = FeatureNormalizer()
    norm.register_params("m1", ["f1", "f2"], mean=[10.0, 20.0], std=[2.0, 5.0])
    result = norm.normalize("m1", {"f1": 12.0, "f2": 25.0})
    assert abs(result["f1"] - 1.0) < 1e-6  # (12-10)/2
    assert abs(result["f2"] - 1.0) < 1e-6  # (25-20)/5


def test_serving_metrics():
    from mentat.feature_store.serving import ServingMetrics
    m = ServingMetrics()
    m.record_request(1.0, cache_hit=True, contract_valid=True)
    m.record_request(2.0, cache_hit=False, contract_valid=False)
    metrics = m.get_metrics()
    assert metrics["total_requests"] == 2
    assert metrics["cache_hits"] == 1
    assert metrics["contract_failures"] == 1


def test_serving_api_endpoint():
    from mentat.api.event_bus import reset_event_bus, init_event_bus
    reset_event_bus()
    init_event_bus()
    from mentat.api.app import app
    from starlette.testclient import TestClient
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/features/serving/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert "serving" in data
    assert "cache" in data
    reset_event_bus()
