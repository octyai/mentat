# Venue-agnostic bundle builder: generalizes build_polymarket_bundle() for any venue.

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mentat.venues.base import VenueAdapter

logger = logging.getLogger(__name__)


def build_venue_bundle(
    adapter: VenueAdapter,
    trade_data_path: Path,
    output_dir: Path,
    *,
    spot_prices: list[float] | np.ndarray | None = None,
    spot_timestamps: list[int] | np.ndarray | None = None,
    market_meta: dict[str, Any] | None = None,
    name: str | None = None,
    alpha: float = 0.05,
    random_state: int = 42,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Build a venue-agnostic edge bundle.

    Delegates venue-specific normalization to the adapter, then runs
    the standard analysis pipeline (account stats, hypothesis suite).

    Args:
        adapter: VenueAdapter instance (polymarket, kalshi, etc.)
        trade_data_path: Path to trade data (CSV/Parquet).
        output_dir: Output directory for the bundle.
        spot_prices: Optional spot price series.
        spot_timestamps: Optional spot timestamps (ms).
        market_meta: Optional market metadata dict.
        name: Bundle name.
        alpha: Significance level for hypothesis tests.
        random_state: Random seed.
        artifacts_index_path: Optional artifacts index path.

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.inference.bundle import compute_account_stats
    from mentat.inference.hypothesis import run_hypothesis_suite
    from mentat.inference.schema import load_trade_events

    output_dir = Path(output_dir)
    bundle_name = name or f"{adapter.venue_name}_edge"

    # Load trades
    trades_df = load_trade_events(trade_data_path)

    # Compute account stats
    account_stats = compute_account_stats(trades_df)

    # Hypothesis suite
    results = run_hypothesis_suite(trades_df, alpha=alpha)
    results_dicts = [r.to_dict() for r in results]

    # Dataset hash
    ds_hash = hashlib.sha256(
        f"{len(trades_df)}:{account_stats.get('total_pnl', 0):.4f}".encode()
    ).hexdigest()[:16]

    # Write bundle
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.VENUE_EDGE,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    writer.add_json("edge_summary.json", {
        "venue": adapter.venue_name,
        "fee_schedule": adapter.get_fee_schedule().to_dict(),
        "n_trades": len(trades_df),
        "account_stats": account_stats,
    })
    writer.add_json("venue_metadata.json", adapter.to_dict())
    writer.add_json("account_stats.json", account_stats)
    writer.add_json("hypothesis_results.json", {
        "alpha": alpha,
        "n_vectors": len(results_dicts),
        "n_significant": sum(1 for r in results_dicts if r.get("significant")),
        "results": results_dicts,
    })

    if market_meta:
        writer.add_json("market_meta.json", market_meta)

    # Generate report
    n_significant = sum(1 for r in results_dicts if r.get("significant"))
    lines = [
        f"# {adapter.venue_name.title()} Venue Edge Report\n",
        f"## Venue: {adapter.venue_name}\n",
        f"- Fee schedule: {adapter.get_fee_schedule().to_dict()}\n",
        f"## Account Stats\n",
        f"- Trades: {len(trades_df)}",
        f"- Total PnL: {account_stats.get('total_pnl', 0):.4f}\n",
        f"## Hypothesis Tests\n",
        f"- Alpha: {alpha}",
        f"- Significant: {n_significant} / {len(results_dicts)}\n",
    ]
    writer.write_report("\n".join(lines))

    writer.finalize(dataset_hash=ds_hash, seed=random_state)

    validate_bundle(output_dir)
    logger.info(
        "venue edge bundle validated venue=%s name=%s",
        adapter.venue_name,
        bundle_name,
    )

    return output_dir
