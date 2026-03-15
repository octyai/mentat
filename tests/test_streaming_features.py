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
