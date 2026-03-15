"""Concept drift detection triggers for online learning."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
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
class DriftResult:
    """Result of a drift detection check."""
    detected: bool
    method: str
    statistic: float
    threshold: float
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "method": self.method,
            "statistic": self.statistic,
            "threshold": self.threshold,
            **self.details,
        }


class ConceptDriftDetector:
    """Multi-method concept drift detector."""

    def __init__(
        self,
        window_size: int = 500,
        page_hinkley_threshold: float = 50.0,
        page_hinkley_alpha: float = 0.005,
        ks_test_threshold: float = 0.05,
    ) -> None:
        self.window_size = window_size
        self.ph_threshold = page_hinkley_threshold
        self.ph_alpha = page_hinkley_alpha
        self.ks_threshold = ks_test_threshold
        self._reference: np.ndarray | None = None
        self._current: deque[float] = deque(maxlen=window_size)
        self._ph_sum = 0.0
        self._ph_min = float("inf")
        self._ph_count = 0
        self._ph_mean = 0.0

    def set_reference(self, values: np.ndarray) -> None:
        """Set reference distribution for KS test."""
        self._reference = values.copy()

    def add_value(self, value: float) -> None:
        """Add a new value for online detection."""
        self._current.append(value)
        # Page-Hinkley update
        self._ph_count += 1
        self._ph_mean += (value - self._ph_mean) / self._ph_count
        self._ph_sum += value - self._ph_mean - self.ph_alpha
        self._ph_min = min(self._ph_min, self._ph_sum)

    def check_page_hinkley(self) -> DriftResult:
        """Page-Hinkley test for mean shift detection."""
        stat = self._ph_sum - self._ph_min
        detected = bool(stat > self.ph_threshold)
        if detected:
            _try_emit("online_learning.drift_detected", {
                "method": "page_hinkley",
                "statistic": float(stat),
            })
        return DriftResult(
            detected=detected,
            method="page_hinkley",
            statistic=float(stat),
            threshold=self.ph_threshold,
        )

    def check_ks_test(self) -> DriftResult:
        """Kolmogorov-Smirnov test on feature distributions."""
        from scipy.stats import ks_2samp

        if self._reference is None or len(self._current) < 30:
            return DriftResult(detected=False, method="ks_test", statistic=0.0, threshold=self.ks_threshold)

        current_arr = np.array(self._current)
        stat, p_value = ks_2samp(self._reference, current_arr)
        detected = bool(p_value < self.ks_threshold)

        if detected:
            _try_emit("online_learning.drift_detected", {
                "method": "ks_test",
                "statistic": float(stat),
                "p_value": float(p_value),
            })

        return DriftResult(
            detected=detected,
            method="ks_test",
            statistic=float(stat),
            threshold=self.ks_threshold,
            details={"p_value": float(p_value)},
        )

    def check_adwin(self) -> DriftResult:
        """Simplified ADWIN: detect change by comparing window halves."""
        values = np.array(self._current)
        if len(values) < 20:
            return DriftResult(detected=False, method="adwin", statistic=0.0, threshold=2.0)

        mid = len(values) // 2
        left_mean = np.mean(values[:mid])
        right_mean = np.mean(values[mid:])
        left_std = max(np.std(values[:mid]), 1e-10)
        right_std = max(np.std(values[mid:]), 1e-10)

        # Z-test approximation
        pooled_std = np.sqrt((left_std**2 / mid) + (right_std**2 / (len(values) - mid)))
        z_stat = abs(left_mean - right_mean) / max(pooled_std, 1e-10)
        detected = bool(z_stat > 2.0)  # ~95% confidence

        if detected:
            _try_emit("online_learning.drift_detected", {
                "method": "adwin",
                "statistic": float(z_stat),
            })

        return DriftResult(
            detected=detected,
            method="adwin",
            statistic=float(z_stat),
            threshold=2.0,
        )

    def check_all(self) -> list[DriftResult]:
        """Run all drift detection methods."""
        results = [
            self.check_page_hinkley(),
            self.check_ks_test(),
            self.check_adwin(),
        ]
        return results

    def reset(self) -> None:
        """Reset detector state."""
        self._current.clear()
        self._ph_sum = 0.0
        self._ph_min = float("inf")
        self._ph_count = 0
        self._ph_mean = 0.0
