# Tests for ExecutionDB (Phase 4 Step 3).
# Uses a stateful in-memory mock backend (no SQLite / PosixPath).

from __future__ import annotations

import threading
from typing import Any

import pytest


# ---------------------------------------------------------------------------
# Stateful mock backend for ExecutionDB
# ---------------------------------------------------------------------------


class _ExecMockBackend:
    """In-memory mock DatabaseBackend for ExecutionDB tests."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        self._executions: dict[str, dict[str, Any]] = {}
        self._predictions: dict[str, dict[str, Any]] = {}
        self._snapshots: list[dict[str, Any]] = []
        self._attributions: dict[str, dict[str, Any]] = {}

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "execution_results" in s and s.startswith("insert"):
                (trade_id, strategy_id, model_id, venue, side, price, size, fee,
                 timestamp_ms, market_id, slippage_ticks, latency_ms, settled,
                 settlement_price, realized_pnl, model_predicted_score, signal_ts_ms,
                 leader_address, regime_label) = params
                self._executions[trade_id] = {
                    "trade_id": trade_id, "strategy_id": strategy_id, "model_id": model_id,
                    "venue": venue, "side": side, "price": float(price), "size": float(size),
                    "fee": float(fee), "timestamp_ms": timestamp_ms, "market_id": market_id,
                    "slippage_ticks": slippage_ticks, "latency_ms": latency_ms,
                    "settled": bool(settled) if settled else False,
                    "settlement_price": settlement_price,
                    "realized_pnl": float(realized_pnl) if realized_pnl is not None else None,
                    "model_predicted_score": model_predicted_score,
                    "signal_ts_ms": signal_ts_ms,
                    "leader_address": leader_address or "",
                    "regime_label": regime_label,
                }
                return 1

            if "execution_results" in s and "update" in s and "settled" in s:
                settlement_price, realized_pnl, trade_id = params
                if trade_id in self._executions:
                    self._executions[trade_id]["settled"] = True
                    self._executions[trade_id]["settlement_price"] = settlement_price
                    self._executions[trade_id]["realized_pnl"] = float(realized_pnl)
                    return 1
                return 0

            if "prediction_records" in s and s.startswith("insert"):
                (prediction_id, trade_id, strategy_id, model_id,
                 predicted_score, predicted_direction, actual_direction,
                 actual_pnl, correct, created_at) = params
                self._predictions[prediction_id] = {
                    "prediction_id": prediction_id, "trade_id": trade_id,
                    "strategy_id": strategy_id, "model_id": model_id,
                    "predicted_score": predicted_score,
                    "predicted_direction": predicted_direction,
                    "actual_direction": actual_direction,
                    "actual_pnl": actual_pnl,
                    "correct": correct,
                    "created_at": created_at,
                }
                return 1

            if "prediction_records" in s and "update" in s:
                actual_direction, actual_pnl, correct, trade_id = params
                for rec in self._predictions.values():
                    if rec["trade_id"] == trade_id:
                        rec["actual_direction"] = actual_direction
                        rec["actual_pnl"] = actual_pnl
                        rec["correct"] = correct
                        return 1
                return 0

            if ("model_snapshots" in s or "model_performance_snapshots" in s) and s.startswith("insert"):
                (snapshot_id, model_id, strategy_id, snapshot_at, n_trades, n_settled,
                 total_pnl, win_rate, avg_latency_ms, prediction_accuracy, data) = params
                self._snapshots.append({
                    "snapshot_id": snapshot_id, "model_id": model_id,
                    "strategy_id": strategy_id, "snapshot_at": snapshot_at,
                    "n_trades": n_trades, "n_settled": n_settled,
                    "total_pnl": total_pnl, "win_rate": win_rate,
                    "avg_latency_ms": avg_latency_ms,
                    "prediction_accuracy": prediction_accuracy,
                    "data": data,
                })
                return 1

            if "trade_attributions" in s and s.startswith("insert"):
                (trade_id, leader_address, venue, realized_pnl,
                 leader_alpha, timing_slippage, fee_drag,
                 regime_mismatch, correlation_cost,
                 regime_at_trade, regime_at_training, attribution_ts) = params
                self._attributions[trade_id] = {
                    "trade_id": trade_id, "leader_address": leader_address,
                    "venue": venue, "realized_pnl": float(realized_pnl),
                    "leader_alpha": float(leader_alpha),
                    "timing_slippage": float(timing_slippage),
                    "fee_drag": float(fee_drag),
                    "regime_mismatch": float(regime_mismatch),
                    "correlation_cost": float(correlation_cost),
                    "regime_at_trade": regime_at_trade,
                    "regime_at_training": regime_at_training,
                    "attribution_ts": attribution_ts,
                }
                return 1

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "execution_results" in s and "where trade_id" in s:
                return self._executions.get(params[0])

            if "prediction_records" in s and "where trade_id" in s:
                trade_id = params[0]
                for rec in self._predictions.values():
                    if rec["trade_id"] == trade_id:
                        return rec
                return None

            # aggregate metrics for execution_results
            if "execution_results" in s and "count" in s and "sum" in s and "avg" in s:
                model_id = params[0]
                rows = [r for r in self._executions.values() if r["model_id"] == model_id]
                n_trades = len(rows)
                n_settled = sum(1 for r in rows if r.get("settled"))
                total_pnl = sum(r.get("realized_pnl") or 0.0 for r in rows if r.get("settled"))
                latencies = [r["latency_ms"] for r in rows if r.get("latency_ms") is not None]
                avg_latency = sum(latencies) / len(latencies) if latencies else None
                slippages = [r["slippage_ticks"] for r in rows if r.get("slippage_ticks") is not None]
                avg_slippage = sum(slippages) / len(slippages) if slippages else None
                total_fees = sum(r.get("fee") or 0.0 for r in rows)
                return {
                    "n_trades": n_trades, "n_settled": n_settled,
                    "total_pnl": total_pnl, "avg_latency_ms": avg_latency,
                    "avg_slippage_ticks": avg_slippage, "total_fees": total_fees,
                }

            # win count
            if "execution_results" in s and "count" in s and "wins" in s:
                model_id = params[0]
                wins = sum(
                    1 for r in self._executions.values()
                    if r["model_id"] == model_id and r.get("settled") and (r.get("realized_pnl") or 0) > 0
                )
                return {"wins": wins}

            # prediction accuracy aggregate
            if "prediction_records" in s and "count" in s:
                model_id = params[0]
                recs = [r for r in self._predictions.values() if r["model_id"] == model_id]
                total = len(recs)
                correct_count = sum(1 for r in recs if r.get("correct") is True)
                settled_count = sum(1 for r in recs if r.get("correct") is not None)
                return {"total": total, "correct_count": correct_count, "settled_count": settled_count}

            if "trade_attributions" in s and "where trade_id" in s:
                return self._attributions.get(params[0])

        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "execution_results" in s and "where 1=1" in s:
                rows = list(self._executions.values())
                p = list(params)
                if "strategy_id=%s" in s:
                    sid = p.pop(0)
                    rows = [r for r in rows if r["strategy_id"] == sid]
                if "model_id=%s" in s:
                    mid = p.pop(0)
                    rows = [r for r in rows if r["model_id"] == mid]
                if "settled=true" in s:
                    rows = [r for r in rows if r.get("settled")]
                rows.sort(key=lambda r: r["timestamp_ms"], reverse=True)
                limit = p[0] if len(p) > 0 else 100
                offset = p[1] if len(p) > 1 else 0
                return rows[offset:offset + limit]

            if ("model_snapshots" in s or "model_performance_snapshots" in s) and "where model_id" in s:
                model_id = params[0]
                limit = params[1] if len(params) > 1 else 50
                rows = [r for r in self._snapshots if r["model_id"] == model_id]
                rows.sort(key=lambda r: r["snapshot_at"], reverse=True)
                return rows[:limit]

            if "trade_attributions" in s and "where leader_address" in s:
                leader_address = params[0]
                limit = params[1] if len(params) > 1 else 100
                rows = [r for r in self._attributions.values() if r["leader_address"] == leader_address]
                rows.sort(key=lambda r: r["attribution_ts"], reverse=True)
                return rows[:limit]

            if "trade_attributions" in s:
                limit = params[0] if len(params) > 0 else 100
                rows = sorted(self._attributions.values(), key=lambda r: r["attribution_ts"], reverse=True)
                return list(rows)[:limit]

        return []

    def close(self) -> None:
        self._closed = True

    @property
    def is_closed(self) -> bool:
        return self._closed


def _make_db():
    from mentat.execution.db import ExecutionDB
    return ExecutionDB(_ExecMockBackend())


class TestExecutionDB:
    def test_create_db(self):
        db = _make_db()
        assert db is not None
        db.close()

    def test_insert_and_get_execution(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        er = ExecutionResult(
            trade_id="t1", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.65, size=10.0,
            fee=0.20, timestamp_ms=1000000,
        )
        db.insert_execution(er)
        result = db.get_execution("t1")
        assert result is not None
        assert result["trade_id"] == "t1"
        assert result["price"] == 0.65
        db.close()

    def test_get_nonexistent(self):
        db = _make_db()
        assert db.get_execution("nonexistent") is None
        db.close()

    def test_settle_execution(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        er = ExecutionResult(
            trade_id="t2", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.5, size=1.0,
            fee=0.01, timestamp_ms=1000,
        )
        db.insert_execution(er)
        assert db.settle_execution("t2", 1.0, 0.49) is True
        result = db.get_execution("t2")
        assert result["settled"] is True
        assert result["realized_pnl"] == 0.49
        db.close()

    def test_settle_nonexistent(self):
        db = _make_db()
        assert db.settle_execution("nope", 1.0, 0.0) is False
        db.close()

    def test_list_executions(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        for i in range(5):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
            )
            db.insert_execution(er)
        results = db.list_executions()
        assert len(results) == 5
        db.close()

    def test_list_filter_strategy(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        for i, sid in enumerate(["s1", "s1", "s2"]):
            er = ExecutionResult(
                trade_id=f"t-{sid}-{i}", strategy_id=sid, model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
            )
            db.insert_execution(er)
        results = db.list_executions(strategy_id="s1")
        assert len(results) == 2
        db.close()

    def test_list_settled_only(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        er1 = ExecutionResult(trade_id="t1", strategy_id="s1", model_id="m1",
                              venue="p", side="buy", price=0.5, size=1.0, fee=0.01, timestamp_ms=1000)
        er2 = ExecutionResult(trade_id="t2", strategy_id="s1", model_id="m1",
                              venue="p", side="buy", price=0.5, size=1.0, fee=0.01, timestamp_ms=1001,
                              settled=True, realized_pnl=0.1)
        db.insert_execution(er1)
        db.insert_execution(er2)
        assert len(db.list_executions(settled_only=True)) == 1
        db.close()

    def test_execution_metrics(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        for i in range(10):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i, latency_ms=5.0,
                settled=True, realized_pnl=0.1 if i % 2 == 0 else -0.05,
            )
            db.insert_execution(er)
        metrics = db.get_execution_metrics("m1")
        assert metrics["n_trades"] == 10
        assert metrics["n_settled"] == 10
        assert metrics["win_rate"] > 0
        db.close()

    def test_insert_and_get_prediction(self):
        from mentat.execution.schema import PredictionRecord
        db = _make_db()
        pr = PredictionRecord(
            prediction_id="p1", trade_id="t1",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        db.insert_prediction(pr)
        acc = db.get_prediction_accuracy("m1")
        assert acc["total"] == 1
        db.close()

    def test_settle_prediction(self):
        from mentat.execution.schema import PredictionRecord
        db = _make_db()
        pr = PredictionRecord(
            prediction_id="p1", trade_id="t1",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        db.insert_prediction(pr)
        assert db.settle_prediction("t1", "buy", 10.0) is True
        acc = db.get_prediction_accuracy("m1")
        assert acc["accuracy"] == 1.0
        db.close()

    def test_settle_prediction_wrong(self):
        from mentat.execution.schema import PredictionRecord
        db = _make_db()
        pr = PredictionRecord(
            prediction_id="p2", trade_id="t2",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        db.insert_prediction(pr)
        db.settle_prediction("t2", "sell", -5.0)
        acc = db.get_prediction_accuracy("m1")
        assert acc["accuracy"] == 0.0
        db.close()

    def test_insert_and_get_snapshot(self):
        db = _make_db()
        snapshot = {
            "snapshot_id": "snap1", "model_id": "m1", "strategy_id": "s1",
            "snapshot_at": "2026-01-01T00:00:00Z", "n_trades": 10,
            "n_settled": 5, "total_pnl": 1.5, "win_rate": 0.6,
            "avg_latency_ms": 5.0, "prediction_accuracy": 0.7,
            "data": {"total_fees": 0.5},
        }
        db.insert_snapshot(snapshot)
        timeline = db.get_timeline("m1")
        assert len(timeline) == 1
        assert timeline[0]["snapshot_id"] == "snap1"
        assert "data" in timeline[0]
        db.close()

    def test_timeline_ordering(self):
        db = _make_db()
        for i in range(3):
            db.insert_snapshot({
                "snapshot_id": f"s{i}", "model_id": "m1", "strategy_id": "s1",
                "snapshot_at": f"2026-01-0{i+1}T00:00:00Z",
                "data": {},
            })
        timeline = db.get_timeline("m1")
        assert len(timeline) == 3
        assert timeline[0]["snapshot_id"] == "s2"  # newest first
        db.close()

    def test_prediction_accuracy_empty(self):
        db = _make_db()
        acc = db.get_prediction_accuracy("nonexistent")
        assert acc["total"] == 0
        assert acc["accuracy"] == 0.0
        db.close()

    def test_multiple_models(self):
        from mentat.execution.schema import ExecutionResult
        db = _make_db()
        for model in ["m1", "m2"]:
            er = ExecutionResult(
                trade_id=f"t-{model}", strategy_id="s1", model_id=model,
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000, settled=True, realized_pnl=0.1,
            )
            db.insert_execution(er)
        m1 = db.get_execution_metrics("m1")
        m2 = db.get_execution_metrics("m2")
        assert m1["n_trades"] == 1
        assert m2["n_trades"] == 1
        db.close()
