# Leader quality score: composite 0–100 rating for copy-worthiness.

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class LeaderQualityScore:
    """Composite quality score for a leader."""

    score: float  # 0–100
    grade: str  # A, B, C, D, F
    components: dict[str, float]  # sub-scores
    recommendation: str  # "strong_copy", "copy", "monitor", "avoid"

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "grade": self.grade,
            "components": self.components,
            "recommendation": self.recommendation,
        }


def compute_leader_quality(
    leader_features: dict[str, Any],
    classification: dict[str, Any],
    temporal_arb: dict[str, Any],
    edge_summary: dict[str, Any],
    research_context: dict[str, float | None] | None = None,
) -> LeaderQualityScore:
    """Compute composite leader quality score.

    Components (weights):
    - Edge quality (30%): mean edge, favorable trade %
    - Classification confidence (20%): how clearly the leader fits a family
    - Temporal robustness (20%): copy survivability
    - Win rate quality (15%): adjusted win rate
    - Risk profile (15%): payoff ratio, PnL skew

    When research_context is provided, a venue intelligence modifier (±5 pts)
    adjusts the final composite based on venue calibration quality and
    market microstructure signals.

    Args:
        leader_features: From compute_leader_features().
        classification: From classify_leader().
        temporal_arb: From temporal_arb_score().
        edge_summary: From edge_summary().
        research_context: Optional venue-level research features from
            get_research_context(). None means no adjustment.

    Returns:
        LeaderQualityScore with composite score and components.
    """
    components: dict[str, float] = {}

    # ── Edge quality (0–100) ──
    mean_edge = edge_summary.get("mean_edge", 0.0)
    favorable_pct = edge_summary.get("favorable_pct", 50.0)
    # Scale: 0.05+ edge → 100, 0 → 50, -0.05 → 0
    edge_score = max(0.0, min(100.0, 50.0 + mean_edge * 1000))
    # Bonus for high favorable %
    edge_score = edge_score * 0.7 + (favorable_pct / 100) * 100 * 0.3
    components["edge_quality"] = round(edge_score, 1)

    # ── Classification confidence (0–100) ──
    conf = classification.get("primary_confidence", 0.25)
    # 0.25 (uniform) → 0, 1.0 → 100
    class_score = max(0.0, min(100.0, (conf - 0.25) / 0.75 * 100))
    components["classification_confidence"] = round(class_score, 1)

    # ── Temporal robustness (0–100) ──
    tarb_class = temporal_arb.get("classification", "uncertain")
    decay_at_5 = temporal_arb.get("decay_at_5", 0.5)
    if tarb_class == "robust":
        tarb_score = 90.0
    elif tarb_class == "copyable":
        tarb_score = 60.0 + (1 - decay_at_5) * 30
    elif tarb_class == "latency_arb":
        tarb_score = 10.0
    else:
        tarb_score = 40.0
    components["temporal_robustness"] = round(tarb_score, 1)

    # ── Win rate quality (0–100) ──
    win_rate = leader_features.get("win_rate", 0.5)
    # 0.5 → 50, 0.7 → 100, 0.3 → 0
    wr_score = max(0.0, min(100.0, (win_rate - 0.3) / 0.4 * 100))
    components["win_rate_quality"] = round(wr_score, 1)

    # ── Risk profile (0–100) ──
    payoff = leader_features.get("payoff_ratio", 1.0)
    skew = leader_features.get("pnl_skew", 0.0)
    # Payoff > 1 is good; positive skew is good
    risk_score = min(100.0, max(0.0, payoff * 30 + max(0, skew) * 10 + 20))
    components["risk_profile"] = round(risk_score, 1)

    # ── Weighted composite ──
    weights = {
        "edge_quality": 0.30,
        "classification_confidence": 0.20,
        "temporal_robustness": 0.20,
        "win_rate_quality": 0.15,
        "risk_profile": 0.15,
    }
    composite = sum(components[k] * weights[k] for k in weights)

    # ── Venue intelligence modifier (±5 pts, from research features) ──
    if research_context:
        from mentat.polymarket.research_context import venue_intelligence_modifier
        venue_mod = venue_intelligence_modifier(research_context)
        if venue_mod != 0.0:
            components["venue_intelligence"] = venue_mod
            composite += venue_mod

    composite = round(max(0.0, min(100.0, composite)), 1)

    # Grade
    if composite >= 80:
        grade = "A"
    elif composite >= 65:
        grade = "B"
    elif composite >= 50:
        grade = "C"
    elif composite >= 35:
        grade = "D"
    else:
        grade = "F"

    # Recommendation
    if composite >= 70 and tarb_class != "latency_arb":
        recommendation = "strong_copy"
    elif composite >= 50 and tarb_class != "latency_arb":
        recommendation = "copy"
    elif composite >= 35:
        recommendation = "monitor"
    else:
        recommendation = "avoid"

    result = LeaderQualityScore(
        score=composite,
        grade=grade,
        components=components,
        recommendation=recommendation,
    )

    logger.info("leader quality: score=%.1f grade=%s rec=%s", composite, grade, recommendation)
    return result
