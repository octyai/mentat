"""Tests for streaming feature computation (M-PRD-119)."""

from __future__ import annotations


def test_streaming_engine_ingest():
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    config = StreamingConfig(window_size=10)
    engine = StreamingFeatureEngine(config)
    # Ingest won't produce features without proper market data, but should not crash
    result = engine.ingest("BTC", {"price": 50000, "volume": 100})
    assert result is None or isinstance(result, dict)


def test_streaming_engine_status():
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig())
    status = engine.get_status()
    assert "entities" in status
    assert "compute_count" in status
    assert "latency_p50_ms" in status


def test_multi_entity_engine():
    from mentat.feature_store.streaming import MultiEntityFeatureEngine, StreamingConfig
    engine = MultiEntityFeatureEngine(StreamingConfig(max_entities=5))
    for i in range(10):
        engine.ingest(f"entity_{i}", {"price": i * 100})
    status = engine.get_status()
    assert status["total_entities"] <= 5


def test_streaming_rsi():
    from mentat.feature_store.indicator_adapters import StreamingRSI
    rsi = StreamingRSI(period=5)
    values = [44, 44.25, 44.5, 43.75, 44.5, 44.25, 43.5, 44, 44.25, 43.75]
    results = []
    for v in values:
        r = rsi.update(v)
        if r is not None:
            results.append(r)
    assert len(results) > 0
    assert all(0 <= r <= 100 for r in results)


def test_streaming_rsi_checkpoint():
    from mentat.feature_store.indicator_adapters import StreamingRSI
    rsi1 = StreamingRSI(period=5)
    for v in [44, 44.25, 44.5, 43.75, 44.5, 44.25]:
        rsi1.update(v)
    state = rsi1.checkpoint()
    rsi2 = StreamingRSI(period=5)
    rsi2.restore(state)
    # Both should produce same next result
    assert rsi1.update(43.5) == rsi2.update(43.5)


def test_streaming_atr():
    from mentat.feature_store.indicator_adapters import StreamingATR
    atr = StreamingATR(period=3)
    bars = [(10, 8, 9), (11, 9, 10), (10.5, 8.5, 9.5), (12, 9, 11)]
    results = []
    for h, l, c in bars:
        r = atr.update(h, l, c)
        if r is not None:
            results.append(r)
    assert len(results) > 0


def test_streaming_bbwidth():
    from mentat.feature_store.indicator_adapters import StreamingBBWidth
    bb = StreamingBBWidth(period=3)
    results = []
    for v in [100, 102, 98, 101, 99]:
        r = bb.update(v)
        if r is not None:
            results.append(r)
    assert len(results) > 0
    assert all(r >= 0 for r in results)


# ---------------------------------------------------------------------------
# StreamingFeatureEngine: deeper coverage
# ---------------------------------------------------------------------------


def test_streaming_engine_buffer_size():
    """get_buffer_size tracks entity buffer depth."""
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig(window_size=5))
    assert engine.get_buffer_size("ETH") == 0
    engine.ingest("ETH", {"price": 100})
    assert engine.get_buffer_size("ETH") == 1
    engine.ingest("ETH", {"price": 101})
    assert engine.get_buffer_size("ETH") == 2


def test_streaming_engine_buffer_maxlen():
    """Buffer respects window_size maxlen."""
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig(window_size=3))
    for i in range(10):
        engine.ingest("BTC", {"price": 50000 + i})
    assert engine.get_buffer_size("BTC") == 3


def test_streaming_engine_insufficient_data():
    """_compute_features returns None with < 2 snapshots."""
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig())
    # Only 1 snapshot -> None
    result = engine.ingest("SOL", {"price": 100})
    assert result is None


def test_streaming_engine_latency_tracking():
    """_record_latency tracks SLA breaches."""
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig(sla_ms=1.0))
    engine._record_latency(0.5)  # Under SLA
    assert engine._sla_breaches == 0
    engine._record_latency(2.0)  # Over SLA
    assert engine._sla_breaches == 1
    assert len(engine._latencies) == 2


def test_streaming_engine_latency_cap():
    """Latency history is capped at _max_latencies."""
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig())
    engine._max_latencies = 5
    for i in range(10):
        engine._record_latency(float(i))
    assert len(engine._latencies) == 5


def test_streaming_engine_status_fields():
    """get_status includes all expected metrics fields."""
    from mentat.feature_store.streaming import StreamingFeatureEngine, StreamingConfig
    engine = StreamingFeatureEngine(StreamingConfig(sla_ms=10.0))
    engine._record_latency(5.0)
    engine._record_latency(15.0)
    status = engine.get_status()
    assert "entities" in status
    assert "compute_count" in status
    assert "sla_breaches" in status
    assert "latency_p50_ms" in status
    assert "latency_p95_ms" in status
    assert "latency_p99_ms" in status
    assert status["sla_ms"] == 10.0
    assert status["sla_breaches"] == 1


def test_streaming_engine_empty_status():
    """get_status works with no latency data."""
    from mentat.feature_store.streaming import StreamingFeatureEngine
    engine = StreamingFeatureEngine()
    status = engine.get_status()
    assert status["compute_count"] == 0
    assert status["entities"] == 0


# ---------------------------------------------------------------------------
# MultiEntityFeatureEngine: deeper coverage
# ---------------------------------------------------------------------------


def test_multi_entity_lru_eviction():
    """MultiEntityFeatureEngine evicts oldest entities at capacity."""
    from mentat.feature_store.streaming import MultiEntityFeatureEngine, StreamingConfig
    engine = MultiEntityFeatureEngine(StreamingConfig(max_entities=3))
    engine.ingest("A", {"price": 1})
    engine.ingest("B", {"price": 2})
    engine.ingest("C", {"price": 3})
    # D should evict A
    engine.ingest("D", {"price": 4})
    status = engine.get_status()
    assert status["total_entities"] == 3
    assert "A" not in status["entities"]
    assert "D" in status["entities"]


def test_multi_entity_lru_access_refreshes():
    """Accessing an entity moves it to end of LRU."""
    from mentat.feature_store.streaming import MultiEntityFeatureEngine, StreamingConfig
    engine = MultiEntityFeatureEngine(StreamingConfig(max_entities=3))
    engine.ingest("A", {"price": 1})
    engine.ingest("B", {"price": 2})
    engine.ingest("C", {"price": 3})
    # Access A (moves to end)
    engine.ingest("A", {"price": 10})
    # D should evict B (oldest not-accessed), not A
    engine.ingest("D", {"price": 4})
    status = engine.get_status()
    assert "A" in status["entities"]
    assert "B" not in status["entities"]


def test_multi_entity_status_fields():
    """MultiEntityFeatureEngine status includes expected fields."""
    from mentat.feature_store.streaming import MultiEntityFeatureEngine, StreamingConfig
    engine = MultiEntityFeatureEngine(StreamingConfig(max_entities=100))
    engine.ingest("X", {"price": 1})
    status = engine.get_status()
    assert status["total_entities"] == 1
    assert status["max_entities"] == 100
    assert "X" in status["entities"]


def test_multi_entity_get_engine_returns_same_instance():
    """get_engine returns the same engine for the same entity."""
    from mentat.feature_store.streaming import MultiEntityFeatureEngine
    multi = MultiEntityFeatureEngine()
    e1 = multi.get_engine("BTC")
    e2 = multi.get_engine("BTC")
    assert e1 is e2
