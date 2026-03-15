"""Temporal attention model: numpy/scipy-based attention as sklearn-compatible estimator."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class TemporalAttentionConfig:
    """Configuration for temporal attention model."""
    window_length: int = 10
    n_heads: int = 4
    hidden_dim: int = 32
    learning_rate: float = 0.01
    n_epochs: int = 50
    batch_size: int = 64
    random_state: int = 42
    dropout_rate: float = 0.1


class TemporalAttentionEstimator:
    """Numpy/scipy-based temporal attention as sklearn-compatible estimator.

    Implements fit(), predict(), predict_proba() for pipeline compatibility.
    Input: 3D array (n_samples, window_length, n_features) or 2D (auto-reshaped).
    """

    def __init__(self, config: TemporalAttentionConfig | None = None) -> None:
        self.config = config or TemporalAttentionConfig()
        self._rng = np.random.RandomState(self.config.random_state)
        self._fitted = False
        # Model parameters (initialized in fit)
        self._W_q: np.ndarray | None = None  # Query weights
        self._W_k: np.ndarray | None = None  # Key weights
        self._W_v: np.ndarray | None = None  # Value weights
        self._W_out: np.ndarray | None = None  # Output projection
        self._b_out: np.ndarray | None = None
        self._classes: np.ndarray = np.array([-1, 1])
        self._n_features: int = 0
        self._scaler_mean: np.ndarray | None = None
        self._scaler_std: np.ndarray | None = None

    def _init_weights(self, n_features: int) -> None:
        """Xavier initialization."""
        d = self.config.hidden_dim
        scale_qk = np.sqrt(2.0 / (n_features + d))
        scale_v = np.sqrt(2.0 / (n_features + d))
        self._W_q = self._rng.randn(n_features, d) * scale_qk
        self._W_k = self._rng.randn(n_features, d) * scale_qk
        self._W_v = self._rng.randn(n_features, d) * scale_v
        self._W_out = self._rng.randn(d, 2) * np.sqrt(2.0 / (d + 2))
        self._b_out = np.zeros(2)
        self._n_features = n_features

    def _prepare_3d(self, X: np.ndarray) -> np.ndarray:
        """Ensure X is 3D (n_samples, window_length, n_features)."""
        if X.ndim == 3:
            return X
        if X.ndim == 2:
            n_samples, total = X.shape
            wl = self.config.window_length
            if total % wl == 0:
                n_feat = total // wl
                return X.reshape(n_samples, wl, n_feat)
            # Fall back: treat as window_length=1
            return X.reshape(n_samples, 1, total)
        raise ValueError(f"Expected 2D or 3D input, got {X.ndim}D")

    def _attention_forward(self, X_3d: np.ndarray) -> np.ndarray:
        """Forward pass through attention + output projection.

        Returns logits (n_samples, 2).
        """
        n_samples, seq_len, n_feat = X_3d.shape

        # Q, K, V projections: (n_samples, seq_len, hidden_dim)
        Q = X_3d @ self._W_q
        K = X_3d @ self._W_k
        V = X_3d @ self._W_v

        # Scaled dot-product attention
        d_k = self.config.hidden_dim
        scores = np.matmul(Q, K.transpose(0, 2, 1)) / np.sqrt(d_k)  # (n, seq, seq)

        # Softmax
        scores_max = scores.max(axis=-1, keepdims=True)
        exp_scores = np.exp(scores - scores_max)
        attn_weights = exp_scores / (exp_scores.sum(axis=-1, keepdims=True) + 1e-10)

        # Weighted values
        context = np.matmul(attn_weights, V)  # (n, seq, hidden)

        # Pool over sequence (mean)
        pooled = context.mean(axis=1)  # (n, hidden)

        # Output projection
        logits = pooled @ self._W_out + self._b_out  # (n, 2)
        return logits

    def _softmax(self, logits: np.ndarray) -> np.ndarray:
        """Softmax over last dimension."""
        shifted = logits - logits.max(axis=-1, keepdims=True)
        exp = np.exp(shifted)
        return exp / (exp.sum(axis=-1, keepdims=True) + 1e-10)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "TemporalAttentionEstimator":
        """Fit the temporal attention model."""
        X_3d = self._prepare_3d(X)
        n_samples, seq_len, n_feat = X_3d.shape

        # Normalize
        self._scaler_mean = X_3d.reshape(-1, n_feat).mean(axis=0)
        self._scaler_std = X_3d.reshape(-1, n_feat).std(axis=0) + 1e-8
        X_norm = (X_3d - self._scaler_mean) / self._scaler_std

        # Init weights
        self._init_weights(n_feat)

        # Convert labels to class indices (0 or 1)
        self._classes = np.unique(y)
        if len(self._classes) == 2:
            y_idx = (y == self._classes[1]).astype(int)
        else:
            y_idx = y.astype(int)

        # One-hot
        y_onehot = np.zeros((n_samples, 2))
        y_onehot[np.arange(n_samples), y_idx] = 1.0

        # Mini-batch SGD
        lr = self.config.learning_rate
        for epoch in range(self.config.n_epochs):
            indices = self._rng.permutation(n_samples)
            epoch_loss = 0.0
            n_batches = 0

            for start in range(0, n_samples, self.config.batch_size):
                batch_idx = indices[start:start + self.config.batch_size]
                X_batch = X_norm[batch_idx]
                y_batch = y_onehot[batch_idx]
                bs = len(batch_idx)

                # Forward
                logits = self._attention_forward(X_batch)
                probs = self._softmax(logits)

                # Cross-entropy loss
                loss = -np.mean(np.sum(y_batch * np.log(probs + 1e-10), axis=1))
                epoch_loss += loss
                n_batches += 1

                # Backward (gradient of output layer only for efficiency)
                d_logits = (probs - y_batch) / bs

                # Pool gradient
                d_pooled = d_logits  # (bs, 2)

                # Output layer gradient
                X_3d_batch = X_batch
                Q = X_3d_batch @ self._W_q
                K = X_3d_batch @ self._W_k
                V = X_3d_batch @ self._W_v

                d_k = self.config.hidden_dim
                scores = np.matmul(Q, K.transpose(0, 2, 1)) / np.sqrt(d_k)
                scores_max = scores.max(axis=-1, keepdims=True)
                exp_scores = np.exp(scores - scores_max)
                attn_weights = exp_scores / (exp_scores.sum(axis=-1, keepdims=True) + 1e-10)
                context = np.matmul(attn_weights, V)
                pooled = context.mean(axis=1)

                # Update output weights
                grad_W_out = pooled.T @ d_logits
                grad_b_out = d_logits.sum(axis=0)
                self._W_out -= lr * grad_W_out
                self._b_out -= lr * grad_b_out

                # Simplified: update attention weights with small gradient step
                d_pooled_expanded = d_logits @ self._W_out.T  # (bs, hidden)
                d_context = np.repeat(d_pooled_expanded[:, np.newaxis, :], X_batch.shape[1], axis=1) / X_batch.shape[1]

                # V gradient
                d_V = np.matmul(attn_weights.transpose(0, 2, 1), d_context)
                grad_W_v = np.mean([X_3d_batch[i].T @ d_V[i] for i in range(bs)], axis=0)
                self._W_v -= lr * grad_W_v

            if (epoch + 1) % 10 == 0:
                logger.debug("epoch %d/%d loss=%.4f", epoch + 1, self.config.n_epochs, epoch_loss / max(n_batches, 1))

        self._fitted = True
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Predict class labels."""
        proba = self.predict_proba(X)
        indices = np.argmax(proba, axis=1)
        return self._classes[indices]

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Predict class probabilities."""
        if not self._fitted:
            raise ValueError("Model not fitted")
        X_3d = self._prepare_3d(X)
        X_norm = (X_3d - self._scaler_mean) / self._scaler_std
        logits = self._attention_forward(X_norm)
        return self._softmax(logits)

    def get_params(self, deep: bool = True) -> dict[str, Any]:
        """sklearn-compatible get_params."""
        return {
            "config": self.config,
        }

    def set_params(self, **params: Any) -> "TemporalAttentionEstimator":
        """sklearn-compatible set_params."""
        if "config" in params:
            self.config = params["config"]
        return self
