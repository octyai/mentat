# Venue-level research context: query feature store for research-derived signals.

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

# Feature keys per venue (stored as "research.{venue}.{key}" in the feature store).
VENUE_FEATURE_KEYS: dict[str, list[str]] = {
    "polymarket": [
        "brier_score",
        "log_loss",
        "ece",
        "calibration_trades",
    ],
    "kalshi": [
        "calibration_mean_bias",
        "calibration_max_bias",
        "mean_taker_mispricing_pct",
        "mean_combined_mispricing_pct",
        "maker_mean_excess",
        "taker_mean_excess",
    ],
}


def get_research_context(
    venue: str,
    db_path: str | None = None,
) -> dict[str, float | None] | None:
    """Query the feature store for venue-level research features.

    Returns dict mapping short feature names (e.g. "brier_score") to values,
    or None if the feature store is unavailable or contains no research data
    for the given venue.

    Args:
        venue: Venue identifier ("polymarket" or "kalshi").
        db_path: Optional explicit path to the feature store SQLite DB.
            Defaults to MENTAT_FEATURE_STORE_DB_PATH env var / "feature_store.db".

    Returns:
        Dict of feature values, or None.
    """
    try:
        from mentat.feature_store.db import FeatureStoreDB
        from mentat.feature_store.retrieval import FeatureRetrieval
    except ImportError:
        logger.debug("feature store not available, skipping research context")
        return None

    keys = VENUE_FEATURE_KEYS.get(venue)
    if not keys:
        return None

    try:
        # Reuse the app-level singleton when available to avoid connection leaks.
        db = None
        if db_path is None:
            try:
                import sys
                mod = sys.modules.get("mentat.api.app")
                if mod is not None:
                    getter = getattr(mod, "_get_feature_store_db", None)
                    if getter is not None:
                        db = getter()
            except Exception:
                pass
        if db is None:
            db = FeatureStoreDB(db_path)
        retrieval = FeatureRetrieval(db)

        feature_names = [f"research.{venue}.{k}" for k in keys]
        now_ms = int(time.time() * 1000)
        raw = retrieval.get_point_in_time(venue, feature_names, now_ms)

        result: dict[str, float | None] = {}
        for k in keys:
            result[k] = raw.get(f"research.{venue}.{k}")

        if all(v is None for v in result.values()):
            return None

        return result
    except Exception:
        logger.debug("failed to retrieve research context for %s", venue, exc_info=True)
        return None


def venue_intelligence_modifier(
    research_context: dict[str, float | None],
) -> float:
    """Compute a score modifier from venue-level research features.

    Returns a value in [-5.0, +5.0] that adjusts the composite leader
    quality score.  Positive means research data supports confidence in
    edge estimates; negative means edges may be unreliable.

    Signal interpretation:
    - Well-calibrated venue (low Brier/ECE) → edges are more credible → bonus.
    - Poorly calibrated venue → edges might reflect noise → penalty.
    - Low systematic bias → fair market → edges reflect skill.
    - High structural mispricing → taker headwind signal.
    """
    modifier = 0.0

    # ── Calibration quality: Brier score (0–1, lower = better) ──
    brier = research_context.get("brier_score")
    if brier is not None:
        if brier < 0.15:
            modifier += 2.5  # Excellent calibration
        elif brier < 0.25:
            modifier += 1.0  # Good
        elif brier > 0.35:
            modifier -= 2.0  # Poor — edge estimates unreliable

    # ── Expected calibration error (0–1, lower = better) ──
    ece = research_context.get("ece")
    if ece is not None:
        if ece < 0.03:
            modifier += 1.5
        elif ece < 0.08:
            modifier += 0.5
        elif ece > 0.15:
            modifier -= 1.5

    # ── Calibration bias (close to 0 = fair market) ──
    bias = research_context.get("calibration_mean_bias")
    if bias is not None:
        abs_bias = abs(bias)
        if abs_bias < 0.02:
            modifier += 1.0  # Fair market — edges reflect genuine skill
        elif abs_bias > 0.08:
            modifier -= 1.0  # Systematic bias — edges may be structural, not skill

    # ── Maker-taker dynamics ──
    maker_excess = research_context.get("maker_mean_excess")
    taker_excess = research_context.get("taker_mean_excess")
    if maker_excess is not None and taker_excess is not None:
        gap = maker_excess - taker_excess
        if gap > 0.01:
            # Large maker advantage — taker leaders face structural headwind.
            # This is informational; sign depends on leader's role which we
            # don't have here, so apply a mild penalty for market friction.
            modifier -= 0.5
        elif gap < -0.005:
            # Unusual: takers outperform makers — efficient market signal.
            modifier += 0.5

    # ── Taker mispricing cost ──
    mispricing = research_context.get("mean_taker_mispricing_pct")
    if mispricing is not None:
        if mispricing > 3.0:
            modifier -= 1.0  # High taker costs erode edge
        elif mispricing < 0.5:
            modifier += 0.5  # Low friction

    return max(-5.0, min(5.0, round(modifier, 1)))
