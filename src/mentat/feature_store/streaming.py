"""Streaming feature computation engine with per-entity window buffers."""

from __future__ import annotations

import logging
import time
from collections import deque, OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


@dataclass
class StreamingConfig:
    """Configuration for streaming feature engine."""
    window_size: int = 100
    max_entities: int = 1000  # LRU eviction threshold
    sla_ms: float = 50.0  # Max latency SLA in milliseconds


class StreamingFeatureEngine:
    """Per-entity window buffer with feature computation."""

    def __init__(self, config: StreamingConfig | None = None) -> None:
        self.config = config or StreamingConfig()
        self._buffers: dict[str, deque] = {}
        self._lock = Lock()
        self._latencies: list[float] = []
        self._max_latencies = 10000
        self._compute_count = 0
        self._sla_breaches = 0

    def ingest(self, entity_id: str, snapshot: dict[str, Any]) -> dict[str, float] | None:
        """Ingest a market snapshot and compute features.

        Returns feature vector or None if insufficient data.
        """
        start = time.monotonic()

        with self._lock:
            if entity_id not in self._buffers:
                self._buffers[entity_id] = deque(maxlen=self.config.window_size)
            self._buffers[entity_id].append(snapshot)

        # Compute features from buffer
        result = self._compute_features(entity_id)

        # Track latency
        latency_ms = (time.monotonic() - start) * 1000
        self._record_latency(latency_ms)

        if result is not None:
            self._compute_count += 1
            _try_emit("feature.computed", {
                "entity_id": entity_id,
                "latency_ms": round(latency_ms, 2),
            })

        return result

    def _compute_features(self, entity_id: str) -> dict[str, float] | None:
        """Compute features from entity buffer using existing pipeline."""
        with self._lock:
            buf = self._buffers.get(entity_id)
            if buf is None or len(buf) < 2:
                return None
            snapshots = list(buf)

        try:
            import pandas as pd
            from mentat.features.pipeline import compute_features

            df = pd.DataFrame(snapshots)
            if len(df) < 2:
                return None

            features = compute_features(df.iloc[-1], df)
            if features is None:
                return None

            if isinstance(features, dict):
                return {k: float(v) for k, v in features.items() if isinstance(v, (int, float))}
            elif isinstance(features, np.ndarray):
                from mentat.features.pipeline import feature_names
                names = feature_names()
                return dict(zip(names, features.tolist()))
            return None
        except Exception as e:
            logger.debug("feature computation failed for %s: %s", entity_id, e)
            return None

    def _record_latency(self, latency_ms: float) -> None:
        """Record latency and check SLA."""
        self._latencies.append(latency_ms)
        if len(self._latencies) > self._max_latencies:
            self._latencies.pop(0)

        if latency_ms > self.config.sla_ms:
            self._sla_breaches += 1
            _try_emit("feature.sla_breach", {
                "latency_ms": round(latency_ms, 2),
                "sla_ms": self.config.sla_ms,
            })

    def get_status(self) -> dict[str, Any]:
        """Get engine status and latency stats."""
        latencies = self._latencies[-1000:] if self._latencies else []
        lat_arr = np.array(latencies) if latencies else np.array([0.0])

        return {
            "entities": len(self._buffers),
            "compute_count": self._compute_count,
            "sla_breaches": self._sla_breaches,
            "latency_p50_ms": round(float(np.percentile(lat_arr, 50)), 2) if len(lat_arr) > 0 else 0,
            "latency_p95_ms": round(float(np.percentile(lat_arr, 95)), 2) if len(lat_arr) > 0 else 0,
            "latency_p99_ms": round(float(np.percentile(lat_arr, 99)), 2) if len(lat_arr) > 0 else 0,
            "sla_ms": self.config.sla_ms,
        }

    def get_buffer_size(self, entity_id: str) -> int:
        """Get current buffer size for an entity."""
        with self._lock:
            buf = self._buffers.get(entity_id)
            return len(buf) if buf else 0


class MultiEntityFeatureEngine:
    """Multi-entity streaming engine with LRU eviction."""

    def __init__(self, config: StreamingConfig | None = None) -> None:
        self.config = config or StreamingConfig()
        self._engines: OrderedDict[str, StreamingFeatureEngine] = OrderedDict()
        self._lock = Lock()

    def get_engine(self, entity_id: str) -> StreamingFeatureEngine:
        """Get or create engine for entity, with LRU eviction."""
        with self._lock:
            if entity_id in self._engines:
                self._engines.move_to_end(entity_id)
                return self._engines[entity_id]

            # Evict if at capacity
            while len(self._engines) >= self.config.max_entities:
                self._engines.popitem(last=False)

            engine = StreamingFeatureEngine(self.config)
            self._engines[entity_id] = engine
            return engine

    def ingest(self, entity_id: str, snapshot: dict[str, Any]) -> dict[str, float] | None:
        """Ingest snapshot for entity."""
        engine = self.get_engine(entity_id)
        return engine.ingest(entity_id, snapshot)

    def get_status(self) -> dict[str, Any]:
        """Get status across all entities."""
        with self._lock:
            entities = list(self._engines.keys())
        return {
            "total_entities": len(entities),
            "max_entities": self.config.max_entities,
            "entities": entities[:20],  # First 20 for display
        }
