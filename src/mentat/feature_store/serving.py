"""Feature serving metrics and orchestration."""

from __future__ import annotations

import time
import threading
from typing import Any


class ServingMetrics:
    """Track feature serving performance."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._latencies: list[float] = []
        self._max_latencies = 10000
        self._contract_failures = 0

    def record_request(self, latency_ms: float, cache_hit: bool, contract_valid: bool) -> None:
        """Record a serving request."""
        with self._lock:
            self._requests += 1
            if cache_hit:
                self._cache_hits += 1
            else:
                self._cache_misses += 1
            self._latencies.append(latency_ms)
            if len(self._latencies) > self._max_latencies:
                self._latencies.pop(0)
            if not contract_valid:
                self._contract_failures += 1

    def get_metrics(self) -> dict[str, Any]:
        """Get serving metrics."""
        import numpy as np
        with self._lock:
            total = self._cache_hits + self._cache_misses
            lat = self._latencies[-1000:] if self._latencies else [0.0]
            lat_arr = np.array(lat)
            return {
                "total_requests": self._requests,
                "cache_hit_rate": round(self._cache_hits / total, 4) if total > 0 else 0.0,
                "cache_hits": self._cache_hits,
                "cache_misses": self._cache_misses,
                "latency_p50_ms": round(float(np.percentile(lat_arr, 50)), 2),
                "latency_p95_ms": round(float(np.percentile(lat_arr, 95)), 2),
                "latency_p99_ms": round(float(np.percentile(lat_arr, 99)), 2),
                "contract_failures": self._contract_failures,
            }
