"""Bridge between research analysis outputs and the FeatureRegistry.

Registers research-derived features, extracts values from AnalysisOutput,
stores them with lineage tracking.  Runs automatically after API-triggered
analysis runs when the feature store is available.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FeatureSpec:
    """Specification for a single feature extracted from an analysis output."""

    name: str
    description: str
    extractor: str  # "metadata.key" or "data.agg(column)" expression
    entity_id: str  # entity the feature is stored against (e.g. "kalshi", "polymarket")


# ---------------------------------------------------------------------------
# Feature extraction specs per analysis
# ---------------------------------------------------------------------------

RESEARCH_FEATURE_SPECS: dict[str, list[FeatureSpec]] = {
    "polymarket_win_rate_by_price": [
        FeatureSpec("research.polymarket.brier_score", "Polymarket market calibration Brier score", "metadata.brier_score", "polymarket"),
        FeatureSpec("research.polymarket.log_loss", "Polymarket market calibration log loss", "metadata.log_loss", "polymarket"),
        FeatureSpec("research.polymarket.ece", "Polymarket expected calibration error", "metadata.ece", "polymarket"),
        FeatureSpec("research.polymarket.calibration_trades", "Trade count for Polymarket calibration", "metadata.total_trades", "polymarket"),
    ],
    "win_rate_by_price": [
        FeatureSpec("research.kalshi.calibration_mean_bias", "Mean calibration bias across price levels", "data.mean(calibration_bias)", "kalshi"),
        FeatureSpec("research.kalshi.calibration_max_bias", "Max calibration bias across price levels", "data.max(calibration_bias)", "kalshi"),
    ],
    "mispricing_by_price": [
        FeatureSpec("research.kalshi.mean_taker_mispricing_pct", "Mean taker mispricing %", "data.mean(taker_mispricing_pct)", "kalshi"),
        FeatureSpec("research.kalshi.mean_maker_mispricing_pct", "Mean maker mispricing %", "data.mean(maker_mispricing_pct)", "kalshi"),
        FeatureSpec("research.kalshi.mean_combined_mispricing_pct", "Mean combined mispricing %", "data.mean(combined_mispricing_pct)", "kalshi"),
    ],
    "maker_vs_taker_returns": [
        FeatureSpec("research.kalshi.maker_mean_excess", "Mean maker excess return", "data.mean(maker_excess)", "kalshi"),
        FeatureSpec("research.kalshi.taker_mean_excess", "Mean taker excess return", "data.mean(taker_excess)", "kalshi"),
        FeatureSpec("research.kalshi.maker_total_pnl", "Total maker PnL", "data.sum(maker_pnl)", "kalshi"),
        FeatureSpec("research.kalshi.taker_total_pnl", "Total taker PnL", "data.sum(taker_pnl)", "kalshi"),
    ],
    "maker_taker_gap_over_time": [
        FeatureSpec("research.kalshi.latest_maker_taker_gap", "Most recent maker-taker gap", "data.last(maker_excess)", "kalshi"),
    ],
    "volume_over_time": [
        FeatureSpec("research.kalshi.latest_quarterly_volume", "Most recent quarterly volume", "data.last(volume_notional)", "kalshi"),
    ],
    "polymarket_volume_over_time": [
        FeatureSpec("research.polymarket.latest_quarterly_volume", "Most recent quarterly Polymarket volume", "data.last(volume_usd)", "polymarket"),
    ],
    "returns_by_hour": [
        FeatureSpec("research.kalshi.best_hour_excess", "Hour with highest excess return", "data.max(excess_return)", "kalshi"),
        FeatureSpec("research.kalshi.worst_hour_excess", "Hour with lowest excess return", "data.min(excess_return)", "kalshi"),
    ],
    "meta_stats": [
        FeatureSpec("research.kalshi.total_trades", "Total Kalshi trades in dataset", "data.first(total_trades)", "kalshi"),
        FeatureSpec("research.kalshi.total_markets", "Total Kalshi markets in dataset", "data.first(total_markets)", "kalshi"),
    ],
}


def _extract_value(spec: FeatureSpec, output: Any) -> float | None:
    """Extract a feature value from an AnalysisOutput using the spec's extractor.

    Extractor syntax:
    - "metadata.key" — reads output.metadata[key]
    - "data.agg(column)" — runs agg function on output.data[column]
      where agg is one of: mean, sum, max, min, last, first
    """
    extractor = spec.extractor

    if extractor.startswith("metadata."):
        key = extractor[len("metadata."):]
        if output.metadata is None:
            return None
        val = output.metadata.get(key)
        return float(val) if val is not None else None

    if extractor.startswith("data."):
        if output.data is None or output.data.empty:
            return None
        expr = extractor[len("data."):]
        # Parse "agg(column)"
        paren_open = expr.index("(")
        paren_close = expr.index(")")
        agg_fn = expr[:paren_open]
        column = expr[paren_open + 1:paren_close]

        if column not in output.data.columns:
            # Some analyses compute derived columns; try calibration_bias
            if column == "calibration_bias" and "win_rate" in output.data.columns and "price" in output.data.columns:
                series = output.data["win_rate"] - output.data["price"]
            else:
                return None
        else:
            series = output.data[column]

        if agg_fn == "mean":
            return float(series.mean())
        elif agg_fn == "sum":
            return float(series.sum())
        elif agg_fn == "max":
            return float(series.max())
        elif agg_fn == "min":
            return float(series.min())
        elif agg_fn == "last":
            return float(series.iloc[-1])
        elif agg_fn == "first":
            return float(series.iloc[0])

    return None


def register_research_features(registry: Any) -> int:
    """Register all research feature definitions in the FeatureRegistry.

    Idempotent — skips features that already exist.
    Returns number of newly registered features.
    """
    count = 0
    for specs in RESEARCH_FEATURE_SPECS.values():
        for spec in specs:
            existing = registry.get_feature(spec.name)
            if existing is None:
                registry.register_feature(
                    name=spec.name,
                    description=spec.description,
                    data_type="float64",
                    source=f"research.analysis.{spec.entity_id}",
                    metadata={"extractor": spec.extractor, "entity_id": spec.entity_id},
                )
                count += 1
    logger.info("registered %d research features", count)
    return count


def publish_analysis_features(
    analysis_name: str,
    output: Any,
    registry: Any,
    retrieval: Any,
    lineage: Any | None = None,
    timestamp_ms: int | None = None,
) -> dict[str, Any]:
    """Extract feature values from an analysis output and store them.

    Args:
        analysis_name: Name of the analysis that produced the output.
        output: AnalysisOutput from the analysis run.
        registry: FeatureRegistry instance.
        retrieval: FeatureRetrieval instance (has store_values).
        lineage: Optional FeatureLineage instance for provenance tracking.
        timestamp_ms: Timestamp for the feature values. Defaults to now.

    Returns:
        Dict with published feature count and any errors.
    """
    specs = RESEARCH_FEATURE_SPECS.get(analysis_name)
    if not specs:
        return {"published": 0, "analysis": analysis_name, "reason": "no feature specs"}

    if timestamp_ms is None:
        timestamp_ms = int(time.time() * 1000)

    published = 0
    errors: list[str] = []

    for spec in specs:
        try:
            value = _extract_value(spec, output)
            if value is None:
                continue

            feat = registry.get_feature(spec.name)
            if feat is None:
                # Auto-register if not yet registered
                feat = registry.register_feature(
                    name=spec.name,
                    description=spec.description,
                    data_type="float64",
                    source=f"research.analysis.{analysis_name}",
                )

            retrieval.store_values(
                feature_id=feat["feature_id"],
                entity_id=spec.entity_id,
                values=[(timestamp_ms, value)],
            )

            if lineage is not None:
                lineage.record_lineage(
                    feature_id=feat["feature_id"],
                    source_type="research_analysis",
                    source_id=analysis_name,
                    transformation=spec.extractor,
                )

            published += 1
        except Exception as e:
            errors.append(f"{spec.name}: {e}")
            logger.debug("failed to publish feature %s: %s", spec.name, e)

    if published > 0:
        logger.info("published %d features from analysis %s", published, analysis_name)

    return {
        "published": published,
        "analysis": analysis_name,
        "errors": errors if errors else None,
    }


def create_research_feature_set(registry: Any) -> dict[str, Any] | None:
    """Create a feature set containing all research-derived features.

    Idempotent — returns existing set if it already exists.
    """
    existing = registry.get_feature_set("research_analysis_v1")
    if existing is not None:
        return existing

    all_names = []
    for specs in RESEARCH_FEATURE_SPECS.values():
        for spec in specs:
            all_names.append(spec.name)

    return registry.create_feature_set(
        name="research_analysis_v1",
        feature_names=all_names,
        description="Features derived from research analysis module (PMA integration)",
    )
