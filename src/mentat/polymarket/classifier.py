# Leader strategy classification into A–D families.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Strategy families
FAMILY_A = "directional"
FAMILY_B = "breakout"
FAMILY_C = "mean_reversion"
FAMILY_D = "barrier_range"

# Ordered list used for integer-to-family mapping in ML inference
FAMILIES_LIST = [FAMILY_A, FAMILY_B, FAMILY_C, FAMILY_D]


@dataclass
class ClassificationResult:
    """Result of leader strategy classification."""

    primary_family: str  # "directional", "breakout", "mean_reversion", "barrier_range"
    primary_confidence: float  # [0, 1]
    scores: dict[str, float] = field(default_factory=dict)  # family → score
    evidence: list[str] = field(default_factory=list)
    recommendation: str = "uncertain"  # "copy", "dont_copy", "uncertain"
    method: str = "heuristic"  # "heuristic" or "ml_model"

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary_family": self.primary_family,
            "primary_confidence": self.primary_confidence,
            "scores": self.scores,
            "evidence": self.evidence,
            "recommendation": self.recommendation,
            "method": self.method,
        }


def classify_leader(features: dict[str, Any]) -> ClassificationResult:
    """Classify a leader's strategy into A–D families using heuristics.

    Args:
        features: Leader-level features from compute_leader_features().

    Returns:
        ClassificationResult with family assignment and confidence.
    """
    scores: dict[str, float] = {
        FAMILY_A: 0.0,
        FAMILY_B: 0.0,
        FAMILY_C: 0.0,
        FAMILY_D: 0.0,
    }
    evidence: list[str] = []

    n_trades = features.get("n_trades", 0)
    if n_trades < 10:
        return ClassificationResult(
            primary_family="uncertain",
            primary_confidence=0.0,
            scores=scores,
            evidence=["insufficient trades for classification"],
            recommendation="uncertain",
        )

    # ── A: Directional ──
    # Strong momentum correlation → directional
    for col in ["momentum_corr_spot_return_5", "momentum_corr_spot_return_15"]:
        corr = features.get(col, 0.0)
        if abs(corr) > 0.2:
            scores[FAMILY_A] += abs(corr) * 2
            evidence.append(f"momentum correlation ({col}): {corr:.3f}")

    # Longer holding times suggest directional
    hold_cv = features.get("holding_time_cv", 0.0)
    if hold_cv < 1.0:
        scores[FAMILY_A] += 0.3
        evidence.append(f"consistent holding time (CV={hold_cv:.2f})")

    # ── B: Breakout ──
    # High vol preference + short holding
    high_vol_pct = features.get("high_vol_pct", 0.0)
    if high_vol_pct > 0.4:
        scores[FAMILY_B] += high_vol_pct
        evidence.append(f"high-vol preference: {high_vol_pct:.1%}")

    # Burstiness in timing
    if hold_cv > 2.0:
        scores[FAMILY_B] += 0.3
        evidence.append(f"bursty timing (CV={hold_cv:.2f})")

    # ── C: Mean Reversion ──
    reversion_score = features.get("reversion_score", 0.0)
    if reversion_score > 0.3:
        scores[FAMILY_C] += reversion_score
        evidence.append(f"reversion score: {reversion_score:.3f}")

    # High win rate + low payoff ratio → mean reversion
    win_rate = features.get("win_rate", 0.5)
    payoff = features.get("payoff_ratio", 1.0)
    if win_rate > 0.6 and payoff < 1.5:
        scores[FAMILY_C] += 0.3
        evidence.append(f"high win rate ({win_rate:.1%}) + low payoff ({payoff:.2f})")

    # ── D: Barrier/Range ──
    # Low strike proximity (trades near strike)
    strike_prox = features.get("strike_proximity_mean", 1.0)
    if strike_prox < 0.1:
        scores[FAMILY_D] += (0.1 - strike_prox) * 10
        evidence.append(f"trades near strike (proximity={strike_prox:.3f})")

    # Time-decay sensitivity (short tau)
    tau_mean = features.get("tau_mean", 1.0)
    if tau_mean < 0.001:  # ~ 8 hours
        scores[FAMILY_D] += 0.3
        evidence.append(f"short time-to-expiry (tau={tau_mean:.6f} years)")

    # Normalize scores
    total = sum(scores.values())
    if total > 0:
        for k in scores:
            scores[k] = round(scores[k] / total, 4)
    else:
        # No signal: uniform
        for k in scores:
            scores[k] = 0.25

    # Primary family
    primary = max(scores, key=scores.get)  # type: ignore[arg-type]
    confidence = scores[primary]

    # Recommendation based on edge + temporal-arb compatibility
    edge_positive = features.get("edge_positive_pct", 0.0)
    mean_edge = features.get("mean_edge", 0.0)

    if mean_edge > 0.01 and edge_positive > 0.5:
        recommendation = "copy"
    elif mean_edge < -0.02 or edge_positive < 0.3:
        recommendation = "dont_copy"
    else:
        recommendation = "uncertain"

    result = ClassificationResult(
        primary_family=primary,
        primary_confidence=confidence,
        scores=scores,
        evidence=evidence,
        recommendation=recommendation,
    )

    logger.info(
        "leader classified as %s (%.1f%%) recommendation=%s",
        primary, confidence * 100, recommendation,
    )
    return result


def classify_leader_ml(
    features: dict[str, Any],
    model_path: Path | str | None = None,
) -> ClassificationResult:
    """Classify leader using ML model if available, heuristic fallback.

    Args:
        features: Leader-level features dict.
        model_path: Path to ONNX model file. If None or not found, uses heuristic.

    Returns:
        ClassificationResult with method="ml_model" or method="heuristic".
    """
    if model_path is not None:
        model_path = Path(model_path) if isinstance(model_path, str) else model_path
        if model_path.is_file():
            try:
                return _classify_with_onnx(features, model_path)
            except Exception as e:
                logger.warning("ML classification failed, falling back to heuristic: %s", e)

    return classify_leader(features)


def _classify_with_onnx(features: dict[str, Any], model_path: Path) -> ClassificationResult:
    """Run ONNX model for classification."""
    import json

    import numpy as np

    config_path = model_path.with_suffix(".json")
    if not config_path.is_file():
        raise FileNotFoundError(f"Model config not found: {config_path}")

    config = json.loads(config_path.read_text())
    feature_names = config["feature_names"]
    class_names = config.get("class_names", FAMILIES_LIST)

    # Build feature vector
    X = np.array([[features.get(f, 0.0) for f in feature_names]], dtype=np.float32)

    import onnxruntime as ort

    sess = ort.InferenceSession(str(model_path))
    input_name = sess.get_inputs()[0].name

    # Run inference
    results = sess.run(None, {input_name: X})

    # results[0] = predicted label, results[1] = probabilities (if available)
    pred_label = int(results[0][0])

    if len(results) > 1:
        probs = results[1][0]  # dict or array of probabilities
        if isinstance(probs, dict):
            scores = {class_names[int(k)]: float(v) for k, v in probs.items()}
        else:
            scores = {class_names[i]: float(p) for i, p in enumerate(probs)}
    else:
        scores = {cn: (1.0 if i == pred_label else 0.0) for i, cn in enumerate(class_names)}

    primary_family = class_names[pred_label]
    primary_confidence = scores.get(primary_family, 0.0)

    # Recommendation based on edge (same logic as heuristic)
    edge_positive = features.get("edge_positive_pct", 0.0)
    mean_edge = features.get("mean_edge", 0.0)
    if mean_edge > 0.01 and edge_positive > 0.5:
        recommendation = "copy"
    elif mean_edge < -0.02 or edge_positive < 0.3:
        recommendation = "dont_copy"
    else:
        recommendation = "uncertain"

    return ClassificationResult(
        primary_family=primary_family,
        primary_confidence=primary_confidence,
        scores=scores,
        evidence=["ml_model_inference"],
        recommendation=recommendation,
        method="ml_model",
    )
