# ExecutionDB: SQLite persistence for execution results, predictions, snapshots.

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from mentat.execution.pool import ConnectionPool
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
    """SQLite database for execution results and prediction tracking."""

    def __init__(self, db_path: str | Path, *, pool: ConnectionPool | None = None):
        self.db_path = str(db_path)
        self._pool = pool
        self._conn: sqlite3.Connection | None = None
        self._ensure_tables()

    def _get_conn(self) -> sqlite3.Connection:
        if self._pool is not None:
            return self._pool.get_connection()
        if self._conn is None:
            self._conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=5.0,
            )
            self._conn.row_factory = sqlite3.Row
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA busy_timeout=5000")
        return self._conn

    def _return_conn(self, conn: sqlite3.Connection) -> None:
        """Return connection to pool if using pool mode."""
        if self._pool is not None:
            self._pool.return_connection(conn)

    def _ensure_tables(self) -> None:
        conn = self._get_conn()
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS execution_results (
                    trade_id TEXT PRIMARY KEY,
                    strategy_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    side TEXT NOT NULL,
                    price REAL NOT NULL,
                    size REAL NOT NULL,
                    fee REAL NOT NULL,
                    timestamp_ms INTEGER NOT NULL,
                    market_id TEXT DEFAULT '',
                    slippage_bps REAL DEFAULT 0,
                    latency_ms REAL DEFAULT 0,
                    settled INTEGER DEFAULT 0,
                    settlement_price REAL,
                    realized_pnl REAL,
                    model_predicted_score REAL,
                    signal_ts_ms INTEGER,
                    created_at TEXT DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS prediction_records (
                    prediction_id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    strategy_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    predicted_score REAL NOT NULL,
                    predicted_direction TEXT NOT NULL,
                    actual_direction TEXT,
                    actual_pnl REAL,
                    correct INTEGER,
                    created_at TEXT DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS model_performance_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    model_id TEXT NOT NULL,
                    strategy_id TEXT NOT NULL,
                    snapshot_at TEXT NOT NULL,
                    n_trades INTEGER DEFAULT 0,
                    n_settled INTEGER DEFAULT 0,
                    total_pnl REAL DEFAULT 0,
                    win_rate REAL DEFAULT 0,
                    avg_latency_ms REAL DEFAULT 0,
                    prediction_accuracy REAL DEFAULT 0,
                    data_json TEXT DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS trade_attributions (
                    trade_id TEXT PRIMARY KEY,
                    leader_address TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    realized_pnl REAL NOT NULL,
                    leader_alpha REAL NOT NULL,
                    timing_slippage REAL NOT NULL,
                    fee_drag REAL NOT NULL,
                    regime_mismatch REAL NOT NULL,
                    correlation_cost REAL NOT NULL,
                    regime_at_trade TEXT,
                    regime_at_training TEXT,
                    attribution_ts TEXT NOT NULL,
                    FOREIGN KEY (trade_id) REFERENCES execution_results(trade_id)
                );

                CREATE INDEX IF NOT EXISTS idx_exec_strategy ON execution_results(strategy_id);
                CREATE INDEX IF NOT EXISTS idx_exec_model ON execution_results(model_id);
                CREATE INDEX IF NOT EXISTS idx_exec_ts ON execution_results(timestamp_ms);
                CREATE INDEX IF NOT EXISTS idx_pred_model ON prediction_records(model_id);
                CREATE INDEX IF NOT EXISTS idx_snap_model ON model_performance_snapshots(model_id);
                CREATE INDEX IF NOT EXISTS idx_attr_leader ON trade_attributions(leader_address);
                CREATE INDEX IF NOT EXISTS idx_attr_ts ON trade_attributions(attribution_ts);
            """)
            conn.commit()
        finally:
            self._return_conn(conn)

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
        # Don't close pool here -- pool is shared

    # ── Execution Results CRUD ──

    def insert_execution(self, result: ExecutionResult) -> None:
        """Insert or replace an execution result."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO execution_results
                   (trade_id, strategy_id, model_id, venue, side, price, size, fee,
                    timestamp_ms, market_id, slippage_bps, latency_ms, settled,
                    settlement_price, realized_pnl, model_predicted_score, signal_ts_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (result.trade_id, result.strategy_id, result.model_id, result.venue,
                 result.side, result.price, result.size, result.fee,
                 result.timestamp_ms, result.market_id, result.slippage_bps,
                 result.latency_ms, int(result.settled),
                 result.settlement_price, result.realized_pnl,
                 result.model_predicted_score, result.signal_ts_ms),
            )
            conn.commit()
            logger.debug("inserted execution trade_id=%s", result.trade_id)
            _try_emit("trade.ingested", {"trade_id": result.trade_id, "model_id": result.model_id, "side": result.side})
        finally:
            self._return_conn(conn)

    def settle_execution(self, trade_id: str, settlement_price: float, realized_pnl: float) -> bool:
        """Mark an execution as settled with final PnL."""
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                """UPDATE execution_results SET settled=1, settlement_price=?, realized_pnl=?
                   WHERE trade_id=?""",
                (settlement_price, realized_pnl, trade_id),
            )
            conn.commit()
            updated = cursor.rowcount > 0
            if updated:
                logger.debug("settled execution trade_id=%s pnl=%.4f", trade_id, realized_pnl)
                _try_emit("trade.settled", {"trade_id": trade_id, "realized_pnl": realized_pnl})
            return updated
        finally:
            self._return_conn(conn)

    def get_execution(self, trade_id: str) -> dict[str, Any] | None:
        """Get a single execution result."""
        conn = self._get_conn()
        try:
            row = conn.execute("SELECT * FROM execution_results WHERE trade_id=?", (trade_id,)).fetchone()
            if row is None:
                return None
            return dict(row)
        finally:
            self._return_conn(conn)

    def list_executions(
        self,
        strategy_id: str | None = None,
        model_id: str | None = None,
        settled_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List execution results with optional filters."""
        conn = self._get_conn()
        try:
            query = "SELECT * FROM execution_results WHERE 1=1"
            params: list[Any] = []
            if strategy_id:
                query += " AND strategy_id=?"
                params.append(strategy_id)
            if model_id:
                query += " AND model_id=?"
                params.append(model_id)
            if settled_only:
                query += " AND settled=1"
            query += " ORDER BY timestamp_ms DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._return_conn(conn)

    def get_execution_metrics(self, model_id: str) -> dict[str, Any]:
        """Compute aggregate metrics for a model."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                """SELECT COUNT(*) as n_trades,
                          SUM(CASE WHEN settled=1 THEN 1 ELSE 0 END) as n_settled,
                          COALESCE(SUM(CASE WHEN settled=1 THEN realized_pnl ELSE 0 END), 0) as total_pnl,
                          AVG(latency_ms) as avg_latency_ms,
                          AVG(slippage_bps) as avg_slippage_bps,
                          SUM(fee) as total_fees
                   FROM execution_results WHERE model_id=?""",
                (model_id,),
            ).fetchone()

            metrics = dict(row) if row else {}
            n_settled = metrics.get("n_settled", 0) or 0
            metrics["n_settled"] = n_settled
            metrics["n_trades"] = metrics.get("n_trades", 0) or 0
            metrics["total_pnl"] = metrics.get("total_pnl", 0) or 0
            metrics["total_fees"] = metrics.get("total_fees", 0) or 0

            # Win rate on settled trades
            if n_settled > 0:
                win_row = conn.execute(
                    """SELECT COUNT(*) as wins FROM execution_results
                       WHERE model_id=? AND settled=1 AND realized_pnl > 0""",
                    (model_id,),
                ).fetchone()
                metrics["win_rate"] = round(win_row["wins"] / n_settled, 4) if win_row else 0.0
            else:
                metrics["win_rate"] = 0.0

            metrics["model_id"] = model_id
            return metrics
        finally:
            self._return_conn(conn)

    # ── Prediction Records CRUD ──

    def insert_prediction(self, record: PredictionRecord) -> None:
        """Insert a prediction record."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO prediction_records
                   (prediction_id, trade_id, strategy_id, model_id,
                    predicted_score, predicted_direction, actual_direction,
                    actual_pnl, correct, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (record.prediction_id, record.trade_id, record.strategy_id,
                 record.model_id, record.predicted_score, record.predicted_direction,
                 record.actual_direction, record.actual_pnl,
                 int(record.correct) if record.correct is not None else None,
                 record.created_at),
            )
            conn.commit()
        finally:
            self._return_conn(conn)

    def settle_prediction(self, trade_id: str, actual_direction: str, actual_pnl: float) -> bool:
        """Update prediction with actual outcome."""
        conn = self._get_conn()
        try:
            # Determine correctness
            row = conn.execute(
                "SELECT predicted_direction FROM prediction_records WHERE trade_id=?",
                (trade_id,),
            ).fetchone()
            if row is None:
                return False
            correct = 1 if row["predicted_direction"] == actual_direction else 0
            conn.execute(
                """UPDATE prediction_records SET actual_direction=?, actual_pnl=?, correct=?
                   WHERE trade_id=?""",
                (actual_direction, actual_pnl, correct, trade_id),
            )
            conn.commit()
            return True
        finally:
            self._return_conn(conn)

    def get_prediction_accuracy(self, model_id: str) -> dict[str, Any]:
        """Compute prediction accuracy for a model."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                """SELECT COUNT(*) as total,
                          SUM(CASE WHEN correct=1 THEN 1 ELSE 0 END) as correct_count,
                          SUM(CASE WHEN correct IS NOT NULL THEN 1 ELSE 0 END) as settled_count
                   FROM prediction_records WHERE model_id=?""",
                (model_id,),
            ).fetchone()
            d = dict(row) if row else {"total": 0, "correct_count": 0, "settled_count": 0}
            settled = d.get("settled_count", 0) or 0
            correct = d.get("correct_count", 0) or 0
            d["accuracy"] = round(correct / max(settled, 1), 4)
            d["model_id"] = model_id
            return d
        finally:
            self._return_conn(conn)

    # ── Snapshots ──

    def insert_snapshot(self, snapshot: dict[str, Any]) -> None:
        """Insert a model performance snapshot."""
        conn = self._get_conn()
        try:
            data_json = json.dumps(snapshot.get("data", {}), default=str)
            conn.execute(
                """INSERT OR REPLACE INTO model_performance_snapshots
                   (snapshot_id, model_id, strategy_id, snapshot_at, n_trades, n_settled,
                    total_pnl, win_rate, avg_latency_ms, prediction_accuracy, data_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (snapshot["snapshot_id"], snapshot["model_id"], snapshot.get("strategy_id", ""),
                 snapshot["snapshot_at"], snapshot.get("n_trades", 0),
                 snapshot.get("n_settled", 0), snapshot.get("total_pnl", 0),
                 snapshot.get("win_rate", 0), snapshot.get("avg_latency_ms", 0),
                 snapshot.get("prediction_accuracy", 0), data_json),
            )
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_timeline(self, model_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Get performance timeline (snapshots) for a model."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                """SELECT * FROM model_performance_snapshots
                   WHERE model_id=? ORDER BY snapshot_at DESC LIMIT ?""",
                (model_id, limit),
            ).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                if d.get("data_json"):
                    try:
                        d["data"] = json.loads(d["data_json"])
                    except (json.JSONDecodeError, TypeError):
                        d["data"] = {}
                del d["data_json"]
                results.append(d)
            return results
        finally:
            self._return_conn(conn)

    # ── Trade Attributions ──

    def insert_attribution(self, attribution: Any) -> None:
        """Insert or replace a trade attribution."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO trade_attributions
                   (trade_id, leader_address, venue, realized_pnl,
                    leader_alpha, timing_slippage, fee_drag,
                    regime_mismatch, correlation_cost,
                    regime_at_trade, regime_at_training, attribution_ts)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    attribution.trade_id, attribution.leader_address,
                    attribution.venue, attribution.realized_pnl,
                    attribution.leader_alpha, attribution.timing_slippage,
                    attribution.fee_drag, attribution.regime_mismatch,
                    attribution.correlation_cost, attribution.regime_at_trade,
                    attribution.regime_at_training, attribution.attribution_ts,
                ),
            )
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_attribution(self, trade_id: str) -> dict[str, Any] | None:
        """Get attribution for a single trade."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM trade_attributions WHERE trade_id=?",
                (trade_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            self._return_conn(conn)

    def list_attributions(
        self,
        leader_address: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List attributions, optionally filtered by leader."""
        conn = self._get_conn()
        try:
            if leader_address:
                rows = conn.execute(
                    """SELECT * FROM trade_attributions
                       WHERE leader_address=?
                       ORDER BY attribution_ts DESC LIMIT ?""",
                    (leader_address, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM trade_attributions ORDER BY attribution_ts DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._return_conn(conn)
