# ExecutionDB: persistence for execution results, predictions, snapshots.
# Uses DatabaseBackend abstraction — PostgreSQL + TimescaleDB.

from __future__ import annotations

import json
import logging
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema
from mentat.execution.schema import ExecutionResult, PredictionRecord

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    """Emit an event to the bus if available. Never raises."""
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


class ExecutionDB:
    """Database for execution results and prediction tracking.

    Requires a ``DatabaseBackend`` instance (PostgreSQL).
    """

    def __init__(self, backend: DatabaseBackend) -> None:
        self._backend = backend
        self._ensure_tables()

    def _ensure_tables(self) -> None:
        self._backend.execute_script(get_schema("execution", self._backend.dialect))

    def close(self) -> None:
        pass  # Backend lifecycle is managed by the caller

    # -- Execution Results CRUD --

    def insert_execution(self, result: ExecutionResult) -> None:
        """Insert or replace an execution result."""
        self._backend.execute(
            """INSERT INTO timeseries.execution_results
               (trade_id, strategy_id, model_id, venue, side, price, size, fee,
                timestamp_ms, market_id, slippage_ticks, latency_ms, settled,
                settlement_price, realized_pnl, model_predicted_score, signal_ts_ms,
                leader_address, regime_label)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (trade_id, timestamp_ms) DO UPDATE SET
                strategy_id = EXCLUDED.strategy_id,
                model_id = EXCLUDED.model_id,
                venue = EXCLUDED.venue,
                side = EXCLUDED.side,
                price = EXCLUDED.price,
                size = EXCLUDED.size,
                fee = EXCLUDED.fee,
                market_id = EXCLUDED.market_id,
                slippage_ticks = EXCLUDED.slippage_ticks,
                latency_ms = EXCLUDED.latency_ms,
                settled = EXCLUDED.settled,
                settlement_price = EXCLUDED.settlement_price,
                realized_pnl = EXCLUDED.realized_pnl,
                model_predicted_score = EXCLUDED.model_predicted_score,
                signal_ts_ms = EXCLUDED.signal_ts_ms,
                leader_address = EXCLUDED.leader_address,
                regime_label = EXCLUDED.regime_label""",
            (result.trade_id, result.strategy_id, result.model_id, result.venue,
             result.side, result.price, result.size, result.fee,
             result.timestamp_ms, result.market_id, result.slippage_ticks,
             result.latency_ms, result.settled,
             result.settlement_price, result.realized_pnl,
             result.model_predicted_score, result.signal_ts_ms,
             result.leader_address, result.regime_label),
        )
        logger.debug("inserted execution trade_id=%s", result.trade_id)
        _try_emit("trade.ingested", {"trade_id": result.trade_id, "model_id": result.model_id, "side": result.side})

    def settle_execution(self, trade_id: str, settlement_price: float, realized_pnl: float) -> bool:
        """Mark an execution as settled with final PnL."""
        rows_affected = self._backend.execute(
            """UPDATE timeseries.execution_results SET settled=TRUE, settlement_price=%s, realized_pnl=%s
               WHERE trade_id=%s""",
            (settlement_price, realized_pnl, trade_id),
        )
        updated = rows_affected > 0
        if updated:
            logger.debug("settled execution trade_id=%s pnl=%.4f", trade_id, realized_pnl)
            _try_emit("trade.settled", {"trade_id": trade_id, "realized_pnl": realized_pnl})
        return updated

    def get_execution(self, trade_id: str) -> dict[str, Any] | None:
        """Get a single execution result."""
        return self._backend.fetch_one(
            "SELECT * FROM timeseries.execution_results WHERE trade_id=%s",
            (trade_id,),
        )

    def list_executions(
        self,
        strategy_id: str | None = None,
        model_id: str | None = None,
        settled_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List execution results with optional filters."""
        query = "SELECT * FROM timeseries.execution_results WHERE 1=1"
        params: list[Any] = []
        if strategy_id:
            query += " AND strategy_id=%s"
            params.append(strategy_id)
        if model_id:
            query += " AND model_id=%s"
            params.append(model_id)
        if settled_only:
            query += " AND settled=TRUE"
        query += " ORDER BY timestamp_ms DESC LIMIT %s OFFSET %s"
        params.extend([limit, offset])
        return self._backend.fetch_all(query, tuple(params))

    def get_execution_metrics(self, model_id: str) -> dict[str, Any]:
        """Compute aggregate metrics for a model."""
        row = self._backend.fetch_one(
            """SELECT COUNT(*) as n_trades,
                      SUM(CASE WHEN settled=TRUE THEN 1 ELSE 0 END) as n_settled,
                      COALESCE(SUM(CASE WHEN settled=TRUE THEN realized_pnl ELSE 0 END), 0) as total_pnl,
                      AVG(latency_ms) as avg_latency_ms,
                      AVG(slippage_ticks) as avg_slippage_ticks,
                      SUM(fee) as total_fees
               FROM timeseries.execution_results WHERE model_id=%s""",
            (model_id,),
        )

        metrics = dict(row) if row else {}
        n_settled = metrics.get("n_settled", 0) or 0
        metrics["n_settled"] = n_settled
        metrics["n_trades"] = metrics.get("n_trades", 0) or 0
        metrics["total_pnl"] = metrics.get("total_pnl", 0) or 0
        metrics["total_fees"] = metrics.get("total_fees", 0) or 0

        # Win rate on settled trades
        if n_settled > 0:
            win_row = self._backend.fetch_one(
                """SELECT COUNT(*) as wins FROM timeseries.execution_results
                   WHERE model_id=%s AND settled=TRUE AND realized_pnl > 0""",
                (model_id,),
            )
            metrics["win_rate"] = round(win_row["wins"] / n_settled, 4) if win_row else 0.0
        else:
            metrics["win_rate"] = 0.0

        metrics["model_id"] = model_id
        return metrics

    # -- Prediction Records CRUD --

    def insert_prediction(self, record: PredictionRecord) -> None:
        """Insert a prediction record."""
        self._backend.execute(
            """INSERT INTO timeseries.prediction_records
               (prediction_id, trade_id, strategy_id, model_id,
                predicted_score, predicted_direction, actual_direction,
                actual_pnl, correct, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (prediction_id, created_at) DO UPDATE SET
                trade_id = EXCLUDED.trade_id,
                strategy_id = EXCLUDED.strategy_id,
                model_id = EXCLUDED.model_id,
                predicted_score = EXCLUDED.predicted_score,
                predicted_direction = EXCLUDED.predicted_direction,
                actual_direction = EXCLUDED.actual_direction,
                actual_pnl = EXCLUDED.actual_pnl,
                correct = EXCLUDED.correct""",
            (record.prediction_id, record.trade_id, record.strategy_id,
             record.model_id, record.predicted_score, record.predicted_direction,
             record.actual_direction, record.actual_pnl,
             record.correct,
             record.created_at),
        )

    def settle_prediction(self, trade_id: str, actual_direction: str, actual_pnl: float) -> bool:
        """Update prediction with actual outcome."""
        row = self._backend.fetch_one(
            "SELECT predicted_direction FROM timeseries.prediction_records WHERE trade_id=%s",
            (trade_id,),
        )
        if row is None:
            return False
        correct = True if row["predicted_direction"] == actual_direction else False
        self._backend.execute(
            """UPDATE timeseries.prediction_records SET actual_direction=%s, actual_pnl=%s, correct=%s
               WHERE trade_id=%s""",
            (actual_direction, actual_pnl, correct, trade_id),
        )
        return True

    def get_prediction_accuracy(self, model_id: str) -> dict[str, Any]:
        """Compute prediction accuracy for a model."""
        row = self._backend.fetch_one(
            """SELECT COUNT(*) as total,
                      SUM(CASE WHEN correct=TRUE THEN 1 ELSE 0 END) as correct_count,
                      SUM(CASE WHEN correct IS NOT NULL THEN 1 ELSE 0 END) as settled_count
               FROM timeseries.prediction_records WHERE model_id=%s""",
            (model_id,),
        )
        d = dict(row) if row else {"total": 0, "correct_count": 0, "settled_count": 0}
        settled = d.get("settled_count", 0) or 0
        correct = d.get("correct_count", 0) or 0
        d["accuracy"] = round(correct / max(settled, 1), 4)
        d["model_id"] = model_id
        return d

    # -- Snapshots --

    def insert_snapshot(self, snapshot: dict[str, Any]) -> None:
        """Insert a model performance snapshot."""
        data_json = json.dumps(snapshot.get("data", {}), default=str)
        self._backend.execute(
            """INSERT INTO timeseries.model_snapshots
               (snapshot_id, model_id, strategy_id, snapshot_at, n_trades, n_settled,
                total_pnl, win_rate, avg_latency_ms, prediction_accuracy, data)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (snapshot_id, snapshot_at) DO UPDATE SET
                model_id = EXCLUDED.model_id,
                strategy_id = EXCLUDED.strategy_id,
                n_trades = EXCLUDED.n_trades,
                n_settled = EXCLUDED.n_settled,
                total_pnl = EXCLUDED.total_pnl,
                win_rate = EXCLUDED.win_rate,
                avg_latency_ms = EXCLUDED.avg_latency_ms,
                prediction_accuracy = EXCLUDED.prediction_accuracy,
                data = EXCLUDED.data""",
            (snapshot["snapshot_id"], snapshot["model_id"], snapshot.get("strategy_id", ""),
             snapshot["snapshot_at"], snapshot.get("n_trades", 0),
             snapshot.get("n_settled", 0), snapshot.get("total_pnl", 0),
             snapshot.get("win_rate", 0), snapshot.get("avg_latency_ms", 0),
             snapshot.get("prediction_accuracy", 0), data_json),
        )

    def get_timeline(self, model_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Get performance timeline (snapshots) for a model."""
        rows = self._backend.fetch_all(
            """SELECT * FROM timeseries.model_snapshots
               WHERE model_id=%s ORDER BY snapshot_at DESC LIMIT %s""",
            (model_id, limit),
        )
        results = []
        for d in rows:
            if d.get("data"):
                try:
                    d["data"] = json.loads(d["data"]) if isinstance(d["data"], str) else d["data"]
                except (json.JSONDecodeError, TypeError):
                    d["data"] = {}
            results.append(d)
        return results

    # -- Trade Attributions --

    def insert_attribution(self, attribution: Any) -> None:
        """Insert or replace a trade attribution."""
        self._backend.execute(
            """INSERT INTO timeseries.trade_attributions
               (trade_id, leader_address, venue, realized_pnl,
                leader_alpha, timing_slippage, fee_drag,
                regime_mismatch, correlation_cost,
                regime_at_trade, regime_at_training, attribution_ts)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (trade_id, attribution_ts) DO UPDATE SET
                leader_address = EXCLUDED.leader_address,
                venue = EXCLUDED.venue,
                realized_pnl = EXCLUDED.realized_pnl,
                leader_alpha = EXCLUDED.leader_alpha,
                timing_slippage = EXCLUDED.timing_slippage,
                fee_drag = EXCLUDED.fee_drag,
                regime_mismatch = EXCLUDED.regime_mismatch,
                correlation_cost = EXCLUDED.correlation_cost,
                regime_at_trade = EXCLUDED.regime_at_trade,
                regime_at_training = EXCLUDED.regime_at_training""",
            (
                attribution.trade_id, attribution.leader_address,
                attribution.venue, attribution.realized_pnl,
                attribution.leader_alpha, attribution.timing_slippage,
                attribution.fee_drag, attribution.regime_mismatch,
                attribution.correlation_cost, attribution.regime_at_trade,
                attribution.regime_at_training, attribution.attribution_ts,
            ),
        )

    def get_attribution(self, trade_id: str) -> dict[str, Any] | None:
        """Get attribution for a single trade."""
        return self._backend.fetch_one(
            "SELECT * FROM timeseries.trade_attributions WHERE trade_id=%s",
            (trade_id,),
        )

    def list_attributions(
        self,
        leader_address: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List attributions, optionally filtered by leader."""
        if leader_address:
            return self._backend.fetch_all(
                """SELECT * FROM timeseries.trade_attributions
                   WHERE leader_address=%s
                   ORDER BY attribution_ts DESC LIMIT %s""",
                (leader_address, limit),
            )
        return self._backend.fetch_all(
            "SELECT * FROM timeseries.trade_attributions ORDER BY attribution_ts DESC LIMIT %s",
            (limit,),
        )
