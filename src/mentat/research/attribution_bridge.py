"""Bridge between on-chain blockchain trade data and execution attribution.

Enriches ExecutionResult trade dicts with ground-truth on-chain fees from
blockchain trades, replacing estimated fees with actual on-chain values
for more accurate PnL attribution.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# USDC on Polygon uses 6 decimal places
USDC_DECIMALS = 6
USDC_SCALE = 10 ** USDC_DECIMALS


def onchain_fee_usdc(raw_fee: int) -> float:
    """Convert a raw on-chain fee (uint256, 6 decimals) to USDC float.

    Args:
        raw_fee: Fee in smallest units (e.g. 1_500_000 = 1.5 USDC).

    Returns:
        Fee in USDC as float.
    """
    return raw_fee / USDC_SCALE


def enrich_trade_with_onchain_fee(
    trade: dict[str, Any],
    blockchain_trades: list[Any],
) -> dict[str, Any]:
    """Enrich a trade dict with ground-truth on-chain fee data.

    Matches a trade to a blockchain trade by transaction hash, then replaces
    the estimated fee with the actual on-chain fee.

    Args:
        trade: ExecutionResult dict (must have trade_id, fee, etc.).
        blockchain_trades: List of NormalizedTrade objects from blockchain indexer.
            Each must have raw["on_chain"] == True and raw["fee"] set.

    Returns:
        Trade dict with fee replaced if a match is found.
        Adds "fee_source" key: "on_chain" if matched, "estimated" otherwise.
    """
    enriched = dict(trade)
    enriched["fee_source"] = "estimated"

    tx_hash = trade.get("transaction_hash") or trade.get("tx_hash")
    market_id = trade.get("market_id", "")

    if not tx_hash and not market_id:
        return enriched

    for bt in blockchain_trades:
        raw = getattr(bt, "raw", None) or {}
        if not raw.get("on_chain"):
            continue

        # Match by transaction hash (strongest signal)
        if tx_hash and raw.get("transaction_hash") == tx_hash:
            raw_fee = raw.get("fee", 0)
            if raw_fee:
                enriched["fee"] = onchain_fee_usdc(int(raw_fee))
                enriched["fee_source"] = "on_chain"
                enriched["onchain_maker"] = raw.get("maker", "")
                enriched["onchain_taker"] = raw.get("taker", "")
                logger.debug(
                    "enriched trade %s with on-chain fee: %.6f USDC (raw=%d)",
                    trade.get("trade_id", "?"), enriched["fee"], raw_fee,
                )
            return enriched

    return enriched


def enrich_trades_with_onchain_fees(
    trades: list[dict[str, Any]],
    blockchain_trades: list[Any],
) -> tuple[list[dict[str, Any]], int]:
    """Enrich multiple trades with on-chain fee data.

    Args:
        trades: List of ExecutionResult dicts.
        blockchain_trades: List of NormalizedTrade objects from blockchain indexer.

    Returns:
        Tuple of (enriched trades, number of trades matched).
    """
    enriched = []
    matched = 0
    for trade in trades:
        result = enrich_trade_with_onchain_fee(trade, blockchain_trades)
        if result.get("fee_source") == "on_chain":
            matched += 1
        enriched.append(result)

    if matched > 0:
        logger.info(
            "enriched %d/%d trades with on-chain fees", matched, len(trades),
        )

    return enriched, matched


def compute_fee_accuracy(
    trades: list[dict[str, Any]],
    blockchain_trades: list[Any],
) -> dict[str, Any]:
    """Compare estimated fees against on-chain ground truth.

    Returns accuracy metrics showing how well Crank's fee estimates match
    the actual on-chain fees.

    Args:
        trades: List of ExecutionResult dicts with estimated fees.
        blockchain_trades: List of NormalizedTrade objects from blockchain indexer.

    Returns:
        Dict with accuracy metrics: n_matched, mean_absolute_error,
        mean_relative_error, total_estimated, total_onchain.
    """
    enriched_trades, n_matched = enrich_trades_with_onchain_fees(
        trades, blockchain_trades,
    )

    if n_matched == 0:
        return {
            "n_matched": 0,
            "mean_absolute_error": None,
            "mean_relative_error": None,
            "total_estimated": None,
            "total_onchain": None,
        }

    abs_errors = []
    rel_errors = []
    total_estimated = 0.0
    total_onchain = 0.0

    for original, enriched in zip(trades, enriched_trades):
        if enriched.get("fee_source") != "on_chain":
            continue

        est_fee = abs(float(original.get("fee", 0)))
        actual_fee = abs(float(enriched["fee"]))
        total_estimated += est_fee
        total_onchain += actual_fee

        abs_err = abs(est_fee - actual_fee)
        abs_errors.append(abs_err)

        if actual_fee > 1e-12:
            rel_errors.append(abs_err / actual_fee)

    return {
        "n_matched": n_matched,
        "mean_absolute_error": sum(abs_errors) / len(abs_errors) if abs_errors else None,
        "mean_relative_error": sum(rel_errors) / len(rel_errors) if rel_errors else None,
        "total_estimated": round(total_estimated, 6),
        "total_onchain": round(total_onchain, 6),
    }
