"""Benchmark: compare temporal attention vs LightGBM baseline."""

from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def run_benchmark(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: list[str],
    *,
    attention_config: dict[str, Any] | None = None,
    window_length: int = 10,
) -> dict[str, Any]:
    """Run benchmark comparing temporal attention vs LightGBM.

    Both models are evaluated on the same validation split. LightGBM receives
    flattened 2D input; temporal attention receives the original array (2D or 3D).

    Args:
        X_train: Training features — 2D (n, f) or 3D (n, window, f).
        y_train: Training labels.
        X_val: Validation features — same shape convention as X_train.
        y_val: Validation labels.
        feature_names: Feature names (used for display; length must match last dim).
        attention_config: Optional keyword overrides for TemporalAttentionConfig
            (e.g. {"n_epochs": 20, "hidden_dim": 16}).
        window_length: Sequence length forwarded to TemporalAttentionConfig.

    Returns:
        dict with keys:
            "models": per-model metric dicts (accuracy, f1, roc_auc, duration_ms)
                      or {"error": str} on failure.
            "best_model": name of the model with highest weighted F1 (if any succeeded).
            "best_f1": corresponding F1 score.
    """
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score

    results: dict[str, Any] = {"models": {}}

    # 1. LightGBM baseline
    try:
        import lightgbm as lgb
        start = time.monotonic()
        lgb_model = lgb.LGBMClassifier(
            n_estimators=100, max_depth=6, random_state=42,
            verbose=-1, force_col_wise=True,
        )
        # LightGBM uses 2D data
        X_tr_2d = X_train.reshape(len(X_train), -1) if X_train.ndim == 3 else X_train
        X_val_2d = X_val.reshape(len(X_val), -1) if X_val.ndim == 3 else X_val
        lgb_model.fit(X_tr_2d, y_train)
        lgb_preds = lgb_model.predict(X_val_2d)
        lgb_proba = lgb_model.predict_proba(X_val_2d)
        lgb_duration = (time.monotonic() - start) * 1000

        lgb_acc = accuracy_score(y_val, lgb_preds)
        lgb_f1 = f1_score(y_val, lgb_preds, average="weighted", zero_division=0)
        try:
            lgb_auc = roc_auc_score(y_val, lgb_proba[:, 1])
        except Exception:
            lgb_auc = None

        results["models"]["lightgbm"] = {
            "accuracy": float(lgb_acc),
            "f1": float(lgb_f1),
            "roc_auc": float(lgb_auc) if lgb_auc is not None else None,
            "duration_ms": round(lgb_duration, 2),
        }
    except Exception as e:
        results["models"]["lightgbm"] = {"error": str(e)}

    # 2. Temporal Attention
    try:
        from mentat.training.attention import TemporalAttentionEstimator, TemporalAttentionConfig
        cfg = TemporalAttentionConfig(
            window_length=window_length,
            **(attention_config or {}),
        )
        start = time.monotonic()
        attn_model = TemporalAttentionEstimator(cfg)
        attn_model.fit(X_train, y_train)
        attn_preds = attn_model.predict(X_val)
        attn_proba = attn_model.predict_proba(X_val)
        attn_duration = (time.monotonic() - start) * 1000

        attn_acc = accuracy_score(y_val, attn_preds)
        attn_f1 = f1_score(y_val, attn_preds, average="weighted", zero_division=0)
        try:
            attn_auc = roc_auc_score(y_val, attn_proba[:, 1])
        except Exception:
            attn_auc = None

        results["models"]["temporal_attention"] = {
            "accuracy": float(attn_acc),
            "f1": float(attn_f1),
            "roc_auc": float(attn_auc) if attn_auc is not None else None,
            "duration_ms": round(attn_duration, 2),
        }
    except Exception as e:
        results["models"]["temporal_attention"] = {"error": str(e)}

    # Comparison
    model_results = {k: v for k, v in results["models"].items() if "error" not in v}
    if len(model_results) >= 2:
        best = max(model_results.items(), key=lambda x: x[1].get("f1", 0))
        results["best_model"] = best[0]
        results["best_f1"] = best[1]["f1"]
    elif model_results:
        best = list(model_results.items())[0]
        results["best_model"] = best[0]
        results["best_f1"] = best[1]["f1"]

    logger.info(
        "benchmark complete models=%s best=%s",
        list(results["models"].keys()),
        results.get("best_model", "none"),
    )
    return results
