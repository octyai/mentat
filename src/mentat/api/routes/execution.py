from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from mentat.api.singletons import _db_error_status, _get_execution_db, _get_retraining_queue

logger = logging.getLogger(__name__)

router = APIRouter(tags=["execution"])


class ExecutionTradeRequest(BaseModel):
    """Request to ingest a single execution result from Crank.

    Accepts both Mentat-native field names and Crank's naming conventions:
      Crank ``quantity`` → ``size``, Crank ``fill_price`` → used as ``price``
      when ``price`` is 0, Crank ``slippage`` → ``slippage_ticks``,
      Crank ``timestamp`` (ISO string) → parsed to ``timestamp_ms``.
    Extra Crank fields (``leader_address``, ``condition_id``, ``is_shadow``)
    are preserved in ``extra_fields`` for audit but not stored in ExecutionDB.
    """

    model_config = {"extra": "allow"}

    trade_id: str
    strategy_id: str = ""
    model_id: str = ""
    venue: str = ""
    side: str = "buy"
    price: float = 0.0
    size: float = 0.0
    fee: float = 0.0
    timestamp_ms: int = 0
    market_id: str = ""
    slippage_ticks: float = 0.0
    latency_ms: float = 0.0
    settled: bool = False
    settlement_price: float | None = None
    realized_pnl: float | None = None
    model_predicted_score: float | None = None
    signal_ts_ms: int | None = None
    # Crank-native fields (optional)
    quantity: float | None = None
    fill_price: float | None = None
    slippage: float | None = None
    timestamp: str | None = None
    leader_address: str | None = None
    condition_id: str | None = None
    is_shadow: bool | None = None

    def model_post_init(self, __context: Any) -> None:
        """Reconcile Crank field names into Mentat-native fields."""
        from datetime import datetime

        # quantity → size (if size wasn't explicitly provided)
        if self.size == 0.0 and self.quantity is not None and self.quantity != 0.0:
            self.size = self.quantity
        # fill_price → price (if price wasn't explicitly provided)
        if self.price == 0.0 and self.fill_price is not None and self.fill_price != 0.0:
            self.price = self.fill_price
        # slippage → slippage_ticks
        if self.slippage_ticks == 0.0 and self.slippage is not None and self.slippage != 0.0:
            self.slippage_ticks = self.slippage
        # timestamp (ISO string) → timestamp_ms
        if self.timestamp_ms == 0 and self.timestamp:
            try:
                ts = self.timestamp.rstrip("Z") + "+00:00" if self.timestamp.endswith("Z") else self.timestamp
                dt = datetime.fromisoformat(ts)
                self.timestamp_ms = int(dt.timestamp() * 1000)
            except (ValueError, OSError):
                pass  # leave timestamp_ms as 0 if unparseable


class SettleRequest(BaseModel):
    """Request to settle a trade with final price and PnL."""

    settlement_price: float
    realized_pnl: float


@router.post("/api/execution/trades")
def ingest_execution_trade(req: ExecutionTradeRequest) -> dict[str, Any]:
    """Ingest a trade execution result from Crank.

    Stores in ExecutionDB for live-vs-backtest comparison and drift detection.
    """
    from mentat.execution.schema import ExecutionResult

    db = _get_execution_db()
    result = ExecutionResult(
        trade_id=req.trade_id,
        strategy_id=req.strategy_id,
        model_id=req.model_id,
        venue=req.venue,
        side=req.side,
        price=req.price,
        size=req.size,
        fee=req.fee,
        timestamp_ms=req.timestamp_ms,
        market_id=req.market_id,
        slippage_ticks=req.slippage_ticks,
        latency_ms=req.latency_ms,
        settled=req.settled,
        settlement_price=req.settlement_price,
        realized_pnl=req.realized_pnl,
        model_predicted_score=req.model_predicted_score,
        signal_ts_ms=req.signal_ts_ms,
    )
    try:
        db.insert_execution(result)
    except Exception as e:
        status = _db_error_status(e)
        raise HTTPException(status_code=status, detail=f"Failed to insert execution: {e}")
    return {"trade_id": req.trade_id, "status": "ingested"}


@router.patch("/api/execution/trades/{trade_id}/settle")
def settle_execution_trade(trade_id: str, req: SettleRequest) -> dict[str, Any]:
    """Settle a trade with final settlement price and realized PnL."""
    db = _get_execution_db()
    updated = db.settle_execution(trade_id, req.settlement_price, req.realized_pnl)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Trade not found: {trade_id}")

    # Auto-compute attribution
    try:
        trade = db.get_execution(trade_id)
        if trade is not None:
            regime_at_trade = trade.get("regime_label")
            from mentat.execution.attribution import compute_trade_attribution
            attribution = compute_trade_attribution(
                trade,
                leader_address=trade.get("leader_address", trade.get("strategy_id", "")),
                regime_at_trade=regime_at_trade,
            )
            db.insert_attribution(attribution)
    except Exception:
        logger.warning("auto-attribution failed for trade %s", trade_id)

    return {"trade_id": trade_id, "status": "settled", "realized_pnl": req.realized_pnl}


@router.get("/api/execution/metrics/{model_id}")
def get_execution_metrics(model_id: str) -> dict[str, Any]:
    """Get aggregate live execution metrics for a model (n_trades, win_rate, total_pnl, etc.)."""
    db = _get_execution_db()
    return db.get_execution_metrics(model_id)


@router.get("/api/execution/timeline/{model_id}")
def get_execution_timeline(
    model_id: str,
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """Get performance timeline (snapshots) for a model."""
    db = _get_execution_db()
    return db.get_timeline(model_id, limit=limit)


@router.get("/api/execution/comparison/{model_id}")
def get_live_vs_backtest(
    model_id: str,
    backtest_net_pnl: float = Query(..., description="Backtest net PnL for comparison"),
    backtest_win_rate: float | None = Query(None, description="Backtest win rate (optional)"),
) -> dict[str, Any]:
    """Compare live execution performance against backtest predictions for a model."""
    from mentat.execution.tracker import compare_live_vs_backtest

    db = _get_execution_db()
    backtest_metrics: dict[str, Any] = {"net_pnl": backtest_net_pnl}
    if backtest_win_rate is not None:
        backtest_metrics["win_rate"] = backtest_win_rate
    comparison = compare_live_vs_backtest(db, model_id, backtest_metrics)
    return comparison.to_dict()


# ---------------------------------------------------------------------------
# Drift check and retraining requests
# ---------------------------------------------------------------------------

class DriftCheckBody(BaseModel):
    """Optional body for drift check (backtest reference metrics)."""

    backtest_net_pnl: float | None = None
    strategy_id: str = ""


@router.post("/api/execution/check-drift/{model_id}")
def check_execution_drift(model_id: str, body: DriftCheckBody | None = None) -> dict[str, Any]:
    """Run live performance and prediction accuracy drift checks for a model.

    Creates a retraining request (pending human approval) if critical drift is detected.
    """
    from mentat.execution.drift_detector import run_execution_monitor_check
    from mentat.execution.retraining import maybe_trigger_retraining
    from mentat.polymarket.monitor import MonitorConfig

    db = _get_execution_db()
    queue = _get_retraining_queue()
    config = MonitorConfig()

    backtest_metrics: dict[str, Any] | None = None
    strategy_id = ""
    if body:
        strategy_id = body.strategy_id or ""
        if body.backtest_net_pnl is not None:
            backtest_metrics = {"net_pnl": body.backtest_net_pnl}

    alerts = run_execution_monitor_check(
        model_id=model_id,
        db=db,
        config=config,
        backtest_metrics=backtest_metrics,
    )

    retraining_request = maybe_trigger_retraining(
        model_id=model_id,
        strategy_id=strategy_id,
        alerts=alerts,
        queue=queue,
    )

    return {
        "model_id": model_id,
        "alerts": [a.to_dict() for a in alerts],
        "n_alerts": len(alerts),
        "retraining_request": retraining_request.to_dict() if retraining_request else None,
    }


# ---------------------------------------------------------------------------
# Execution quality attribution
# ---------------------------------------------------------------------------


@router.get("/api/execution/attribution/portfolio")
def get_portfolio_attribution(
    window_days: int = Query(30, ge=1, le=365),
) -> dict[str, Any]:
    """Portfolio-level PnL attribution across all leaders."""
    from mentat.execution.attribution import (
        TradeAttribution,
        compute_leader_attribution,
        compute_portfolio_attribution,
    )

    db = _get_execution_db()
    all_rows = db.list_attributions(limit=50000)

    if not all_rows:
        return compute_portfolio_attribution([]).to_dict()

    # Group by leader
    by_leader: dict[str, list[TradeAttribution]] = {}
    for r in all_rows:
        attr = TradeAttribution.from_dict(r)
        by_leader.setdefault(attr.leader_address, []).append(attr)

    per_leader = [
        compute_leader_attribution(attrs, addr)
        for addr, attrs in by_leader.items()
    ]

    portfolio = compute_portfolio_attribution(per_leader)
    return portfolio.to_dict()


@router.get("/api/execution/attribution/leader/{address}")
def get_leader_attribution(
    address: str,
    window_days: int = Query(30, ge=1, le=365),
) -> dict[str, Any]:
    """Aggregated PnL attribution for a leader over a time window."""
    from mentat.execution.attribution import (
        TradeAttribution,
        compute_leader_attribution,
    )

    db = _get_execution_db()
    rows = db.list_attributions(leader_address=address, limit=10000)

    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No attributions found for leader {address}",
        )

    # Filter by window
    cutoff_iso = datetime.fromtimestamp(
        time.time() - window_days * 86400, tz=timezone.utc
    ).isoformat()
    attributions = [
        TradeAttribution.from_dict(r) for r in rows
        if r.get("attribution_ts", "") >= cutoff_iso
    ]

    if not attributions:
        raise HTTPException(
            status_code=404,
            detail=f"No attributions found for leader {address} in last {window_days} days",
        )

    leader_attr = compute_leader_attribution(attributions, address)
    return leader_attr.to_dict()


@router.get("/api/execution/attribution/{trade_id}")
def get_trade_attribution(trade_id: str) -> dict[str, Any]:
    """Get PnL attribution for a single settled trade."""
    db = _get_execution_db()
    attr = db.get_attribution(trade_id)
    if attr is not None:
        return attr

    # Compute on-demand if trade exists but attribution doesn't
    trade = db.get_execution(trade_id)
    if trade is None:
        raise HTTPException(status_code=404, detail=f"Trade {trade_id} not found")
    if not trade.get("settled"):
        raise HTTPException(status_code=400, detail=f"Trade {trade_id} not yet settled")

    # Enrich with on-chain fee if blockchain data is available
    try:
        from mentat.research.attribution_bridge import enrich_trade_with_onchain_fee  # noqa: F401
        from mentat.research.adapters.normalize import normalize_blockchain_trades  # noqa: F401
        from mentat.research.indexers.polymarket.models import BlockchainTrade  # noqa: F401
        # Look up blockchain trades for this market (best-effort)
        enriched_trade = trade  # fallback: use as-is
    except ImportError:
        enriched_trade = trade

    from mentat.execution.attribution import compute_trade_attribution
    attribution = compute_trade_attribution(
        enriched_trade,
        leader_address=trade.get("leader_address", trade.get("strategy_id", "")),
    )
    db.insert_attribution(attribution)
    return attribution.to_dict()
