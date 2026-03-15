"""Online learning adapter: warm-start retraining with buffer management."""

from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    """Emit an event to the bus if available. Never raises."""
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


@dataclass
class OnlineLearningConfig:
    """Configuration for online learning."""
    buffer_size: int = 10000
    min_samples_for_update: int = 100
    warm_start_estimators: list[str] = field(default_factory=lambda: ["mlp"])
    retrain_estimators: list[str] = field(default_factory=lambda: ["logistic", "ridge", "random_forest"])
    random_state: int = 42


class OnlineLearningAdapter:
    """Adapter for warm-start / incremental model updates.

    For MLP/SGD: uses warm_start=True for incremental fitting.
    For LogReg/Ridge/RF: retrains on combined original + buffer data.
    """

    def __init__(self, config: OnlineLearningConfig | None = None) -> None:
        self.config = config or OnlineLearningConfig()
        self._buffer_X: deque[np.ndarray] = deque(maxlen=self.config.buffer_size)
        self._buffer_y: deque[float] = deque(maxlen=self.config.buffer_size)
        self._update_count = 0
        self._last_update: str | None = None

    def add_sample(self, x: np.ndarray, y: float) -> None:
        """Add a single sample to the update buffer."""
        self._buffer_X.append(x)
        self._buffer_y.append(y)

    def add_batch(self, X: np.ndarray, y: np.ndarray) -> None:
        """Add a batch of samples to the update buffer."""
        for i in range(len(X)):
            self._buffer_X.append(X[i])
            self._buffer_y.append(float(y[i]))

    @property
    def buffer_size(self) -> int:
        return len(self._buffer_X)

    def should_update(self) -> bool:
        """Check if enough samples have accumulated for an update."""
        return self.buffer_size >= self.config.min_samples_for_update

    def execute_warm_start(
        self,
        current_model: Any,
        current_scaler: Any | None,
        feature_names: list[str],
        estimator_type: str = "logistic",
        X_original: np.ndarray | None = None,
        y_original: np.ndarray | None = None,
    ) -> dict[str, Any]:
        """Execute warm-start update cycle.

        For warm_start estimators (MLP): partial_fit or warm_start refit.
        For others: retrain on combined data.
        """
        if self.buffer_size == 0:
            return {"status": "no_data", "buffer_size": 0}

        X_buf = np.array(list(self._buffer_X))
        y_buf = np.array(list(self._buffer_y))

        start = time.monotonic()

        if estimator_type in self.config.warm_start_estimators:
            # Warm start: partial fit
            result = self._warm_start_fit(current_model, current_scaler, X_buf, y_buf)
        else:
            # Retrain on combined
            result = self._retrain_combined(
                current_model, current_scaler, X_buf, y_buf,
                feature_names, estimator_type, X_original, y_original
            )

        duration_ms = (time.monotonic() - start) * 1000
        self._update_count += 1
        self._last_update = datetime.now(timezone.utc).isoformat()

        result.update({
            "duration_ms": round(duration_ms, 2),
            "update_count": self._update_count,
            "buffer_samples_used": len(X_buf),
        })

        _try_emit("online_learning.completed", {
            "update_count": self._update_count,
            "samples": len(X_buf),
            "duration_ms": round(duration_ms, 2),
        })

        return result

    def _warm_start_fit(
        self, model: Any, scaler: Any | None, X: np.ndarray, y: np.ndarray
    ) -> dict[str, Any]:
        """Warm-start fit for MLP/SGD estimators."""
        X_scaled = scaler.transform(X) if scaler is not None else X

        if hasattr(model, "partial_fit"):
            classes = np.unique(y)
            model.partial_fit(X_scaled, y, classes=classes)
        elif hasattr(model, "warm_start"):
            model.warm_start = True
            model.fit(X_scaled, y)
        else:
            model.fit(X_scaled, y)

        preds = model.predict(X_scaled)
        from sklearn.metrics import accuracy_score
        acc = accuracy_score(y, preds)

        return {"method": "warm_start", "accuracy_on_buffer": float(acc), "model": model}

    def _retrain_combined(
        self,
        model: Any,
        scaler: Any | None,
        X_new: np.ndarray,
        y_new: np.ndarray,
        feature_names: list[str],
        estimator_type: str,
        X_original: np.ndarray | None = None,
        y_original: np.ndarray | None = None,
    ) -> dict[str, Any]:
        """Retrain on combined original + new data."""
        if X_original is not None and y_original is not None:
            X_combined = np.vstack([X_original, X_new])
            y_combined = np.concatenate([y_original, y_new])
        else:
            X_combined = X_new
            y_combined = y_new

        # Split for validation
        n = len(X_combined)
        split = int(n * 0.8)
        X_tr, X_val = X_combined[:split], X_combined[split:]
        y_tr, y_val = y_combined[:split], y_combined[split:]

        from mentat.training import train_classifier
        result = train_classifier(
            X_tr, y_tr, X_val, y_val,
            feature_names=feature_names,
            train_time_range=(0, 0),
            val_time_range=(0, 0),
            estimator=estimator_type,
        )

        return {
            "method": "retrain_combined",
            "accuracy_on_buffer": float(result.val_accuracy),
            "model": result.model,
            "scaler": result.scaler,
            "n_combined": n,
        }

    def clear_buffer(self) -> None:
        """Clear the update buffer."""
        self._buffer_X.clear()
        self._buffer_y.clear()

    def get_status(self) -> dict[str, Any]:
        """Get adapter status."""
        return {
            "buffer_size": self.buffer_size,
            "buffer_capacity": self.config.buffer_size,
            "update_count": self._update_count,
            "last_update": self._last_update,
            "min_samples_for_update": self.config.min_samples_for_update,
        }
