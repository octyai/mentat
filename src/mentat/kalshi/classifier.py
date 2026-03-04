# Kalshi leader strategy classification into 4 Kalshi-specific families.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# Kalshi-specific strategy families
FAMILY_EVENT_PREDICTOR = "event_predictor"
FAMILY_LATE_SCALPER = "late_scalper"
FAMILY_LIQUIDITY_PROVIDER = "liquidity_provider"
FAMILY_CATEGORY_SPECIALIST = "category_specialist"

KALSHI_FAMILIES = [
    FAMILY_EVENT_PREDICTOR,
    FAMILY_LATE_SCALPER,
    FAMILY_LIQUIDITY_PROVIDER,
    FAMILY_CATEGORY_SPECIALIST,
]


@dataclass
class KalshiClassificationResult:
    """Result of Kalshi leader strategy classification."""
    primary_family: str
    primary_confidence: float
    scores: dict[str, float] = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    recommendation: str = "uncertain"

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary_family": self.primary_family,
            "primary_confidence": round(self.primary_confidence, 4),
            "scores": {k: round(v, 4) for k, v in self.scores.items()},
            "evidence": self.evidence,
            "recommendation": self.recommendation,
        }


def classify_kalshi_leader(features: dict[str, Any]) -> KalshiClassificationResult:
    """Classify a Kalshi leader into one of 4 families using heuristics.

    Families:
    - event_predictor: High resolution accuracy, diverse markets, early entry
    - late_scalper: Late entries near expiry, high trade frequency, short-term
    - liquidity_provider: Balanced buy/sell, consistent sizing, moderate edge
    - category_specialist: Concentrated in few markets/categories, deep knowledge
    """
    scores: dict[str, float] = {f: 0.0 for f in KALSHI_FAMILIES}
    evidence: list[str] = []

    n_trades = features.get("n_trades", 0)
    if n_trades < 5:
        return KalshiClassificationResult(
            primary_family="uncertain",
            primary_confidence=0.0,
            scores=scores,
            evidence=["insufficient trades"],
            recommendation="uncertain",
        )

    # -- Event Predictor --
    resolution_acc = features.get("resolution_accuracy", 0.5)
    if resolution_acc > 0.55:
        scores[FAMILY_EVENT_PREDICTOR] += (resolution_acc - 0.5) * 4
        evidence.append(f"high resolution accuracy: {resolution_acc:.1%}")

    early_pct = features.get("early_entry_pct", 0.0)
    if early_pct > 0.3:
        scores[FAMILY_EVENT_PREDICTOR] += early_pct * 0.5
        evidence.append(f"early entry preference: {early_pct:.1%}")

    n_markets = features.get("n_markets", 1)
    if n_markets > 3:
        scores[FAMILY_EVENT_PREDICTOR] += 0.2
        evidence.append(f"diverse markets: {n_markets}")

    # -- Late Scalper --
    late_pct = features.get("late_entry_pct", 0.0)
    if late_pct > 0.4:
        scores[FAMILY_LATE_SCALPER] += late_pct
        evidence.append(f"late entry preference: {late_pct:.1%}")

    price_ext = features.get("price_extremeness", 0.0)
    if price_ext > 0.3:
        scores[FAMILY_LATE_SCALPER] += price_ext * 0.5
        evidence.append(f"extreme price preference: {price_ext:.2f}")

    # -- Liquidity Provider --
    buy_ratio = features.get("buy_ratio", 0.5)
    if 0.35 <= buy_ratio <= 0.65:
        balance_score = 1.0 - abs(buy_ratio - 0.5) * 4
        scores[FAMILY_LIQUIDITY_PROVIDER] += balance_score * 0.5
        evidence.append(f"balanced buy/sell ratio: {buy_ratio:.1%}")

    size_consistency = features.get("size_consistency", 0.0)
    if size_consistency > 0.7:
        scores[FAMILY_LIQUIDITY_PROVIDER] += 0.3
        evidence.append(f"consistent sizing: {size_consistency:.2f}")

    # -- Category Specialist --
    concentration = features.get("market_concentration", 0.0)
    if concentration > 0.3:
        scores[FAMILY_CATEGORY_SPECIALIST] += concentration
        evidence.append(f"market concentration: {concentration:.2f}")

    fee_drag = features.get("fee_drag", 0.0)
    if fee_drag < 0.1:
        scores[FAMILY_CATEGORY_SPECIALIST] += 0.2
        evidence.append(f"low fee drag: {fee_drag:.4f}")

    # Normalize
    total = sum(scores.values())
    if total > 0:
        for k in scores:
            scores[k] = scores[k] / total
    else:
        for k in scores:
            scores[k] = 0.25

    primary = max(scores, key=scores.get)  # type: ignore[arg-type]
    confidence = scores[primary]

    # Recommendation
    mean_edge = features.get("mean_edge", 0.0)
    edge_pos = features.get("edge_positive_pct", 0.0)

    if mean_edge > 0.01 and edge_pos > 0.5:
        recommendation = "copy"
    elif mean_edge < -0.02 or edge_pos < 0.3:
        recommendation = "dont_copy"
    else:
        recommendation = "uncertain"

    result = KalshiClassificationResult(
        primary_family=primary,
        primary_confidence=confidence,
        scores=scores,
        evidence=evidence,
        recommendation=recommendation,
    )

    logger.info("kalshi leader classified as %s (%.1f%%)", primary, confidence * 100)
    return result
