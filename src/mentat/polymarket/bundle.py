# Polymarket edge bundle builder: end-to-end pipeline for fair value + edge analysis.

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def generate_edge_report(
    edge_summary: dict[str, Any],
    fair_prob_stats: dict[str, Any],
    market_meta_dict: dict[str, Any],
    feature_names: list[str],
    classification: dict[str, Any] | None = None,
    temporal_arb: dict[str, Any] | None = None,
    config_rec: dict[str, Any] | None = None,
    quality: dict[str, Any] | None = None,
) -> str:
    """Generate markdown report for Polymarket edge bundle."""
    lines = ["# Polymarket Edge Report\n"]

    lines.append("## Market Metadata\n")
    lines.append(f"- Strike: {market_meta_dict.get('strike', 'N/A')}")
    lines.append(f"- Expiry: {market_meta_dict.get('expiry_ts_ms', 'N/A')}")
    lines.append(f"- Settlement rule: {market_meta_dict.get('settlement_rule', 'N/A')}")
    lines.append(f"- Fee rate: {market_meta_dict.get('fee_rate', 'N/A')}\n")

    lines.append("## Fair Probability Model\n")
    lines.append("Model: Lognormal with realized volatility\n")
    for k, v in fair_prob_stats.items():
        lines.append(f"- {k}: {v}")
    lines.append("")

    lines.append("## Edge Summary\n")
    n = edge_summary.get("n_trades", 0)
    lines.append(f"- Total trades: {n}")
    lines.append(f"- Favorable: {edge_summary.get('n_favorable', 0)} ({edge_summary.get('favorable_pct', 0):.1f}%)")
    lines.append(f"- Adverse: {edge_summary.get('n_adverse', 0)}")
    lines.append(f"- Mean edge: {edge_summary.get('mean_edge', 0):.6f}")
    lines.append(f"- Median edge: {edge_summary.get('median_edge', 0):.6f}")
    lines.append(f"- Net edge: {edge_summary.get('net_edge', 0):.6f}")
    lines.append(f"- Edge per dollar: {edge_summary.get('edge_per_dollar', 0):.6f}")
    if edge_summary.get("pnl_favorable_trades") is not None:
        lines.append(f"- PnL (favorable trades): {edge_summary['pnl_favorable_trades']:.2f}")
    if edge_summary.get("pnl_adverse_trades") is not None:
        lines.append(f"- PnL (adverse trades): {edge_summary['pnl_adverse_trades']:.2f}")
    lines.append("")

    if classification:
        lines.append("## Leader Classification\n")
        lines.append(f"- Primary family: **{classification.get('primary_family', 'unknown')}**")
        lines.append(f"- Confidence: {classification.get('primary_confidence', 0):.1%}")
        lines.append(f"- Recommendation: **{classification.get('recommendation', 'uncertain')}**")
        scores = classification.get("scores", {})
        if scores:
            lines.append("\nFamily scores:")
            for family, score in sorted(scores.items(), key=lambda x: -x[1]):
                bar = "█" * int(score * 20) if score > 0 else ""
                lines.append(f"  - {family}: {score:.1%} {bar}")
        evidence = classification.get("evidence", [])
        if evidence:
            lines.append("\nEvidence:")
            for e in evidence:
                lines.append(f"  - {e}")
        lines.append("")

    if temporal_arb:
        lines.append("## Temporal Arbitrage Profile\n")
        lines.append(f"- Classification: **{temporal_arb.get('classification', 'unknown')}**")
        lines.append(f"- EV decay at delay=2: {temporal_arb.get('decay_at_2', 0):.1%}")
        lines.append(f"- EV decay at delay=5: {temporal_arb.get('decay_at_5', 0):.1%}")
        lines.append("")

    if quality:
        lines.append("## Leader Quality Score\n")
        lines.append(f"- Score: **{quality.get('score', 0):.1f}** / 100")
        lines.append(f"- Grade: **{quality.get('grade', 'N/A')}**")
        lines.append(f"- Recommendation: **{quality.get('recommendation', 'N/A')}**")
        comps = quality.get("components", {})
        if comps:
            lines.append("\nComponents:")
            for k, v in comps.items():
                lines.append(f"  - {k}: {v:.1f}")
        lines.append("")

    if config_rec:
        lines.append("## Config Recommendations\n")
        lines.append(f"- Drift tier: {config_rec.get('drift_tier', 'N/A')}")
        lines.append(f"- Min liquidity: ${config_rec.get('min_liquidity', 0):.2f}")
        lines.append(f"- Max spread: {config_rec.get('max_spread', 'N/A')}")
        lines.append(f"- Throttle target: {config_rec.get('throttle_target', 'N/A')} trades/hr")
        lines.append(f"- Daily deploy budget: ${config_rec.get('daily_deploy_budget', 0):.2f}")
        rat = config_rec.get("rationale", {})
        if rat:
            lines.append("\nRationale:")
            for k, v in rat.items():
                lines.append(f"  - {k}: {v}")
        lines.append("")

    lines.append("## Feature Contract\n")
    lines.append(f"{len(feature_names)} features: {', '.join(feature_names[:15])}")
    if len(feature_names) > 15:
        lines.append(f"  ... and {len(feature_names) - 15} more")
    lines.append("")

    return "\n".join(lines)


def build_polymarket_bundle(
    trade_data_path: Path,
    output_dir: Path,
    market_meta_path: Path | dict[str, Any] | None = None,
    *,
    spot_prices: list[float] | np.ndarray | None = None,
    spot_timestamps: list[int] | np.ndarray | None = None,
    strike: float | None = None,
    expiry_ts_ms: int | None = None,
    fee_rate: float = 0.02,
    settlement_rule: str = "above",
    name: str | None = None,
    vol_window: int = 20,
    alpha: float = 0.05,
    random_state: int = 42,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Full pipeline: load trades → features → fair value → edge → bundle.

    Market metadata can be provided via:
    1. market_meta_path (JSON file or dict)
    2. Explicit strike, expiry_ts_ms, fee_rate, settlement_rule kwargs

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.inference.bundle import compute_account_stats
    from mentat.inference.hypothesis import run_hypothesis_suite
    from mentat.inference.schema import load_trade_events
    from mentat.polymarket.edge import edge_summary as compute_edge_summary
    from mentat.polymarket.fair_value import MarketMeta, load_market_meta
    from mentat.polymarket.features import compute_polymarket_features

    output_dir = Path(output_dir)
    bundle_name = name or "polymarket_edge"

    # Load trades
    trades_df = load_trade_events(trade_data_path)

    # Resolve market metadata
    if market_meta_path is not None:
        market_meta = load_market_meta(market_meta_path)
    elif strike is not None and expiry_ts_ms is not None:
        market_meta = MarketMeta(
            strike=strike,
            expiry_ts_ms=expiry_ts_ms,
            fee_rate=fee_rate,
            settlement_rule=settlement_rule,
        )
    else:
        # Infer reasonable defaults from data
        trade_ts = trades_df["event_ts_ms"].values
        market_meta = MarketMeta(
            strike=50_000.0,  # default BTC strike
            expiry_ts_ms=int(trade_ts.max()) + 900_000,  # 15 min after last trade
            fee_rate=fee_rate,
            settlement_rule=settlement_rule,
        )
        logger.warning("no market metadata provided; using defaults (strike=50000)")

    # Generate spot data if not provided
    if spot_prices is None or spot_timestamps is None:
        logger.warning("no spot data provided; generating synthetic spot from trade prices")
        spot_prices_arr = trades_df["price"].values * 100_000  # scale up for BTC-like
        spot_timestamps_arr = trades_df["event_ts_ms"].values
    else:
        spot_prices_arr = np.asarray(spot_prices, dtype=np.float64)
        spot_timestamps_arr = np.asarray(spot_timestamps, dtype=np.int64)

    # Compute features (includes fair value and edge)
    enriched_df, feature_names = compute_polymarket_features(
        trades_df, market_meta, spot_prices_arr, spot_timestamps_arr,
        vol_window=vol_window,
    )

    # Account stats
    account_stats = compute_account_stats(enriched_df)

    # Edge summary
    edge_stats = compute_edge_summary(enriched_df)

    # Fair probability stats
    fair_prob_stats = {
        "mean_fair_prob": round(float(enriched_df["fair_prob"].mean()), 4),
        "std_fair_prob": round(float(enriched_df["fair_prob"].std()), 4),
        "mean_implied_prob": round(float(enriched_df["implied_prob"].mean()), 4),
        "mean_vol": round(float(enriched_df["vol_at_trade"].mean()), 4),
        "mean_tau_years": round(float(enriched_df["tau_years"].mean()), 6),
    }

    # Leader classification
    from mentat.polymarket.leader_features import compute_leader_features
    from mentat.polymarket.classifier import classify_leader
    from mentat.polymarket.temporal_arb import copy_survivability_curve, temporal_arb_score
    from mentat.polymarket.config_recommender import recommend_config
    from mentat.polymarket.leader_quality import compute_leader_quality

    leader_feats = compute_leader_features(enriched_df)
    classification = classify_leader(leader_feats)

    # Temporal-arb scoring
    delays, ev_curve = copy_survivability_curve(enriched_df, max_delay_steps=10)
    tarb = temporal_arb_score(delays, ev_curve)

    # Config recommendations
    config_rec = recommend_config(
        edge_stats, classification.to_dict(), tarb.to_dict(), account_stats,
    )

    # Research context (venue-level signals from feature store)
    try:
        from mentat.polymarket.research_context import get_research_context
        research_ctx = get_research_context("polymarket")
    except ImportError:
        research_ctx = None

    # Leader quality score
    quality = compute_leader_quality(
        leader_feats, classification.to_dict(), tarb.to_dict(), edge_stats,
        research_context=research_ctx,
    )

    # Hypothesis suite
    results = run_hypothesis_suite(enriched_df, alpha=alpha)
    results_dicts = [r.to_dict() for r in results]

    # Dataset hash
    ds_hash = hashlib.sha256(
        f"{len(trades_df)}:{account_stats.get('total_pnl', 0):.4f}".encode()
    ).hexdigest()[:16]

    # Write bundle
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.POLYMARKET_EDGE,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    writer.add_json("edge_summary.json", edge_stats)
    writer.add_json("fair_prob_stats.json", fair_prob_stats)
    writer.add_json("market_meta.json", market_meta.to_dict())
    writer.add_json("account_stats.json", account_stats)
    writer.add_json("hypothesis_results.json", {
        "alpha": alpha,
        "n_vectors": len(results_dicts),
        "n_significant": sum(1 for r in results_dicts if r.get("significant")),
        "results": results_dicts,
    })
    writer.add_json("feature_contract.json", {
        "feature_names": feature_names,
        "polymarket_specific": True,
        "model": "lognormal_fair_prob",
    })
    writer.add_json("leader_classification.json", {
        **classification.to_dict(),
        "leader_features": leader_feats,
    })
    writer.add_json("temporal_arb.json", tarb.to_dict())
    writer.add_json("config_recommendation.json", config_rec.to_dict())
    writer.add_json("leader_quality.json", quality.to_dict())

    # Venue metadata for adapter compatibility
    from mentat.venues.polymarket import PolymarketAdapter
    _adapter = PolymarketAdapter()
    writer.add_json("venue_metadata.json", _adapter.to_dict())

    # Include leader ML model ONNX if available
    _leader_model_path = output_dir / "leader_model.onnx"
    if _leader_model_path.is_file():
        writer.add_file(_leader_model_path, dest_name="leader_model.onnx")
        _leader_config_path = _leader_model_path.with_suffix(".json")
        if _leader_config_path.is_file():
            writer.add_file(_leader_config_path, dest_name="leader_model_config.json")

    report = generate_edge_report(
        edge_stats, fair_prob_stats, market_meta.to_dict(), feature_names,
        classification=classification.to_dict(),
        temporal_arb=tarb.to_dict(),
        config_rec=config_rec.to_dict(),
        quality=quality.to_dict(),
    )
    writer.write_report(report)

    writer.finalize(dataset_hash=ds_hash, seed=random_state)

    validate_bundle(output_dir)
    logger.info("polymarket edge bundle validated name=%s", bundle_name)

    return output_dir
