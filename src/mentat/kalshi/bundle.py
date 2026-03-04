# Kalshi edge bundle builder: end-to-end analysis pipeline.

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def generate_kalshi_edge_report(
    edge_summary: dict[str, Any],
    market_meta_dict: dict[str, Any],
    feature_names: list[str],
    classification: dict[str, Any] | None = None,
    leader_features: dict[str, Any] | None = None,
) -> str:
    """Generate markdown report for Kalshi edge bundle."""
    lines = ["# Kalshi Edge Report\n"]

    lines.append("## Market Metadata\n")
    lines.append(f"- Ticker: {market_meta_dict.get('ticker', 'N/A')}")
    lines.append(f"- Category: {market_meta_dict.get('category', 'N/A')}")
    lines.append(f"- Expiry: {market_meta_dict.get('expiry_ts_ms', 'N/A')}")
    lines.append(f"- Fee model: flat ${market_meta_dict.get('fee_per_contract', 0.07)}/contract\n")

    lines.append("## Edge Summary\n")
    lines.append(f"- Total trades: {edge_summary.get('n_trades', 0)}")
    lines.append(f"- Favorable: {edge_summary.get('n_favorable', 0)} ({edge_summary.get('favorable_pct', 0):.1f}%)")
    lines.append(f"- Mean edge: {edge_summary.get('mean_edge', 0):.6f}")
    lines.append(f"- Net edge: {edge_summary.get('net_edge', 0):.6f}")
    lines.append(f"- Break-even edge: {edge_summary.get('breakeven_edge', 0):.4f}")
    lines.append(f"- Total fees: ${edge_summary.get('total_fee', 0):.2f}\n")

    if classification:
        lines.append("## Leader Classification\n")
        lines.append(f"- Family: **{classification.get('primary_family', 'unknown')}**")
        lines.append(f"- Confidence: {classification.get('primary_confidence', 0):.1%}")
        lines.append(f"- Recommendation: **{classification.get('recommendation', 'uncertain')}**\n")

    lines.append("## Feature Contract\n")
    lines.append(f"{len(feature_names)} features: {', '.join(feature_names[:10])}")
    if len(feature_names) > 10:
        lines.append(f"  ... and {len(feature_names) - 10} more")
    lines.append("")

    return "\n".join(lines)


def build_kalshi_bundle(
    trade_data: list[dict[str, Any]] | pd.DataFrame | str | Path,
    output_dir: str | Path,
    market_meta: Any | None = None,
    *,
    name: str | None = None,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Full Kalshi analysis pipeline: load -> features -> fair value -> edge -> bundle.

    Args:
        trade_data: Trade data (CSV path, JSON path, list of dicts, or DataFrame).
        output_dir: Bundle output directory.
        market_meta: KalshiMarketMeta or dict.
        name: Bundle name.
        artifacts_index_path: Path to artifacts index.

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.kalshi import KalshiMarketMeta, load_kalshi_market_meta
    from mentat.kalshi.classifier import classify_kalshi_leader
    from mentat.kalshi.edge import compute_kalshi_trade_edges, kalshi_edge_summary
    from mentat.kalshi.fair_value import compute_kalshi_fair_probabilities
    from mentat.kalshi.features import compute_kalshi_features
    from mentat.kalshi.leader_features import compute_kalshi_leader_features
    from mentat.kalshi.loader import load_kalshi_trades

    output_dir = Path(output_dir)
    bundle_name = name or "kalshi_edge"

    # Load trades
    df = load_kalshi_trades(trade_data)
    logger.info("loaded %d kalshi trades", len(df))

    # Resolve market meta
    if market_meta is not None:
        if isinstance(market_meta, dict):
            meta = KalshiMarketMeta.from_dict(market_meta)
        elif isinstance(market_meta, KalshiMarketMeta):
            meta = market_meta
        else:
            meta = load_kalshi_market_meta(market_meta)
    else:
        meta = KalshiMarketMeta(ticker="UNKNOWN")

    # Features
    enriched, feature_names = compute_kalshi_features(df, meta)

    # Fair value
    enriched = compute_kalshi_fair_probabilities(enriched, meta)

    # Edge
    enriched = compute_kalshi_trade_edges(enriched, fee_per_contract=meta.fee_per_contract)
    edge_stats = kalshi_edge_summary(enriched)

    # Leader features + classification
    leader_feats = compute_kalshi_leader_features(enriched)
    classification = classify_kalshi_leader(leader_feats)

    # Write bundle
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.KALSHI_EDGE,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    writer.add_json("edge_summary.json", edge_stats)
    writer.add_json("market_meta.json", meta.to_dict())
    writer.add_json("feature_contract.json", {
        "feature_names": feature_names,
        "kalshi_specific": True,
        "fee_model": "flat",
    })
    writer.add_json("leader_classification.json", {
        **classification.to_dict(),
        "leader_features": leader_feats,
    })

    report = generate_kalshi_edge_report(
        edge_stats, meta.to_dict(), feature_names,
        classification=classification.to_dict(),
        leader_features=leader_feats,
    )
    writer.write_report(report)

    ds_hash = hashlib.sha256(f"{len(df)}:{edge_stats.get('net_edge', 0):.4f}".encode()).hexdigest()[:16]
    writer.finalize(dataset_hash=ds_hash)

    validate_bundle(output_dir)
    logger.info("kalshi edge bundle validated name=%s", bundle_name)

    return output_dir
