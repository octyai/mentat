"""Tests for the governance database (M-PRD-059) — PG-only architecture.

GovernanceDB now requires a DatabaseBackend (PostgreSQL).
Tests use GovernanceMockBackend — a stateful in-memory mock that implements
the full backend protocol for the four tables GovernanceDB touches:
  timeseries.audit_log, mentat.model_lineage,
  mentat.promotion_decisions, mentat.model_cards
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from mentat.governance.db import GovernanceDB


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# GovernanceMockBackend
# ---------------------------------------------------------------------------


class GovernanceMockBackend:
    """Stateful in-memory mock for GovernanceDB tests.

    Handles the schema-qualified SQL patterns GovernanceDB issues.
    """

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        # timeseries.audit_log
        self._audit: list[dict[str, Any]] = []
        # mentat.model_lineage
        self._lineage: list[dict[str, Any]] = []
        # mentat.promotion_decisions
        self._decisions: dict[str, dict[str, Any]] = {}  # keyed by decision_id
        # mentat.model_cards
        self._cards: dict[str, dict[str, Any]] = {}  # keyed by model_id

    # -- Protocol --

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()

        with self._lock:
            # audit_log INSERT
            if "timeseries.audit_log" in s and s.startswith("insert"):
                (log_id, timestamp, event_type, actor, correlation_id,
                 entity_type, entity_id, action, details,
                 previous_state, new_state) = params
                # PK enforcement
                for row in self._audit:
                    if row["log_id"] == log_id:
                        raise Exception(f"duplicate log_id {log_id}")
                self._audit.append({
                    "log_id": log_id, "timestamp": timestamp,
                    "event_type": event_type, "actor": actor,
                    "correlation_id": correlation_id, "entity_type": entity_type,
                    "entity_id": entity_id, "action": action,
                    "details": details, "previous_state": previous_state,
                    "new_state": new_state,
                })
                return 1

            # model_lineage INSERT
            if "mentat.model_lineage" in s and s.startswith("insert"):
                (lineage_id, model_id, parent_model_id, dataset_hash,
                 feature_hash, config_hash, training_request_id,
                 promotion_decision_id, created_at, metadata) = params
                self._lineage.append({
                    "lineage_id": lineage_id, "model_id": model_id,
                    "parent_model_id": parent_model_id, "dataset_hash": dataset_hash,
                    "feature_hash": feature_hash, "config_hash": config_hash,
                    "training_request_id": training_request_id,
                    "promotion_decision_id": promotion_decision_id,
                    "created_at": created_at, "metadata": metadata,
                })
                return 1

            # promotion_decisions INSERT ... ON CONFLICT
            if "mentat.promotion_decisions" in s and s.startswith("insert"):
                (decision_id, champion_id, challenger_id, action, reason,
                 metrics, auto_promoted, rolled_back, rolled_back_at, created_at) = params
                self._decisions[decision_id] = {
                    "decision_id": decision_id, "champion_id": champion_id,
                    "challenger_id": challenger_id, "action": action,
                    "reason": reason, "metrics": metrics,
                    "auto_promoted": bool(auto_promoted),
                    "rolled_back": bool(rolled_back),
                    "rolled_back_at": rolled_back_at,
                    "created_at": created_at,
                }
                return 1

            # promotion_decisions UPDATE (rollback)
            if "mentat.promotion_decisions" in s and "set rolled_back" in s:
                rolled_back_at, decision_id = params
                if decision_id in self._decisions:
                    self._decisions[decision_id]["rolled_back"] = True
                    self._decisions[decision_id]["rolled_back_at"] = rolled_back_at
                    return 1
                return 0

            # model_cards INSERT ... ON CONFLICT
            if "mentat.model_cards" in s and s.startswith("insert"):
                (card_id, model_id, model_name, model_type, created_at, updated_at,
                 training_data_summary, performance_metrics,
                 feature_names, hyperparameters, lineage_id, notes) = params
                self._cards[model_id] = {
                    "card_id": card_id, "model_id": model_id,
                    "model_name": model_name, "model_type": model_type,
                    "created_at": created_at, "updated_at": updated_at,
                    "training_data_summary": training_data_summary,
                    "performance_metrics": performance_metrics,
                    "feature_names": feature_names,
                    "hyperparameters": hyperparameters,
                    "lineage_id": lineage_id, "notes": notes,
                }
                return 1

        return 0

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()

        with self._lock:
            # audit_log SELECT
            if "timeseries.audit_log" in s:
                rows = list(self._audit)
                params_list = list(params)
                idx = 0
                if "and entity_id=%s" in s:
                    rows = [r for r in rows if r["entity_id"] == params_list[idx]]
                    idx += 1
                if "and event_type=%s" in s:
                    rows = [r for r in rows if r["event_type"] == params_list[idx]]
                    idx += 1
                if "and timestamp>=%s" in s:
                    rows = [r for r in rows if r["timestamp"] >= params_list[idx]]
                    idx += 1
                # last param is limit
                limit = int(params_list[idx]) if idx < len(params_list) else 100
                rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
                return rows[:limit]

            # model_lineage SELECT WHERE model_id
            if "mentat.model_lineage" in s and "where model_id=%s" in s:
                model_id = params[0]
                rows = [r for r in self._lineage if r["model_id"] == model_id]
                rows = sorted(rows, key=lambda r: r["created_at"], reverse=True)
                if "limit 1" in s:
                    return rows[:1]
                return rows

            # model_lineage SELECT WHERE lineage_id
            if "mentat.model_lineage" in s and "where lineage_id=%s" in s:
                lineage_id = params[0]
                return [r for r in self._lineage if r["lineage_id"] == lineage_id]

            # promotion_decisions SELECT WHERE decision_id
            if "mentat.promotion_decisions" in s and "where decision_id=%s" in s:
                decision_id = params[0]
                row = self._decisions.get(decision_id)
                return [row] if row else []

            # promotion_decisions SELECT ALL (list)
            if "mentat.promotion_decisions" in s and "order by created_at" in s:
                limit = int(params[0]) if params else 100
                rows = sorted(self._decisions.values(), key=lambda r: r["created_at"], reverse=True)
                return list(rows[:limit])

            # model_cards SELECT WHERE model_id
            if "mentat.model_cards" in s and "where model_id=%s" in s:
                model_id = params[0]
                row = self._cards.get(model_id)
                return [row] if row else []

            # model_cards SELECT ALL (list)
            if "mentat.model_cards" in s and "order by updated_at" in s:
                limit = int(params[0]) if params else 100
                rows = sorted(self._cards.values(), key=lambda r: r["updated_at"], reverse=True)
                return list(rows[:limit])

        return []

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        total = 0
        for p in params_list:
            total += self.execute(sql, p)
        return total

    def execute_script(self, sql: str) -> None:
        if self._closed:
            raise RuntimeError("backend is closed")

    def close(self) -> None:
        self._closed = True

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed


def _make_db() -> GovernanceDB:
    return GovernanceDB(GovernanceMockBackend())


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------


def test_tables_created() -> None:
    """GovernanceDB initialises without error against mock backend."""
    db = _make_db()
    assert db._backend is not None
    assert db._backend.dialect == "postgresql"


def test_idempotent_schema() -> None:
    db = _make_db()
    # Calling _init_schema again should not raise
    db._init_schema()


# ---------------------------------------------------------------------------
# Audit Log
# ---------------------------------------------------------------------------


def test_insert_and_query_audit_entry() -> None:
    db = _make_db()
    entry = {
        "log_id": str(uuid4()),
        "timestamp": _ts(),
        "event_type": "promotion.decided",
        "actor": "system",
        "correlation_id": "req-1",
        "entity_type": "model",
        "entity_id": "m1",
        "action": "promoted",
        "details": {"reason": "better sharpe"},
        "previous_state": {"champion": "m0"},
        "new_state": {"champion": "m1"},
    }
    db.insert_audit_entry(entry)
    results = db.query_audit_log(entity_id="m1")
    assert len(results) == 1
    assert results[0]["event_type"] == "promotion.decided"
    assert results[0]["details"]["reason"] == "better sharpe"


def test_query_audit_log_filters() -> None:
    db = _make_db()
    for i in range(5):
        db.insert_audit_entry({
            "log_id": str(uuid4()),
            "timestamp": f"2026-01-0{i + 1}T00:00:00+00:00",
            "event_type": "drift.alert" if i % 2 == 0 else "retrain.requested",
            "entity_id": "m1",
        })
    by_type = db.query_audit_log(event_type="drift.alert")
    assert len(by_type) == 3
    since = db.query_audit_log(since="2026-01-03T00:00:00+00:00")
    assert len(since) == 3  # 03, 04, 05
    limited = db.query_audit_log(limit=2)
    assert len(limited) == 2


def test_audit_log_append_only() -> None:
    db = _make_db()
    lid = str(uuid4())
    db.insert_audit_entry({"log_id": lid, "timestamp": _ts(), "event_type": "test"})
    # Duplicate insert should fail (PK constraint)
    try:
        db.insert_audit_entry({"log_id": lid, "timestamp": _ts(), "event_type": "test2"})
        assert False, "should have raised"
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Model Lineage
# ---------------------------------------------------------------------------


def test_insert_and_get_lineage() -> None:
    db = _make_db()
    lid = str(uuid4())
    db.insert_lineage({
        "lineage_id": lid,
        "model_id": "m2",
        "parent_model_id": "m1",
        "dataset_hash": "abc",
        "feature_hash": "def",
        "config_hash": "ghi",
        "created_at": _ts(),
        "metadata": {"epochs": 10},
    })
    records = db.get_lineage("m2")
    assert len(records) == 1
    assert records[0]["parent_model_id"] == "m1"
    assert records[0]["metadata"]["epochs"] == 10


def test_lineage_chain() -> None:
    db = _make_db()
    for child, parent in [("m1", ""), ("m2", "m1"), ("m3", "m2")]:
        db.insert_lineage({
            "lineage_id": str(uuid4()),
            "model_id": child,
            "parent_model_id": parent,
            "created_at": _ts(),
        })
    chain = db.get_lineage_chain("m3")
    ids = [c["model_id"] for c in chain]
    assert ids == ["m3", "m2", "m1"]


def test_lineage_chain_no_cycle() -> None:
    db = _make_db()
    db.insert_lineage({"lineage_id": "l1", "model_id": "a", "parent_model_id": "b", "created_at": _ts()})
    db.insert_lineage({"lineage_id": "l2", "model_id": "b", "parent_model_id": "a", "created_at": _ts()})
    chain = db.get_lineage_chain("a")
    assert len(chain) <= 2  # cycle detection via visited set


# ---------------------------------------------------------------------------
# Promotion Decisions
# ---------------------------------------------------------------------------


def test_insert_and_get_decision() -> None:
    db = _make_db()
    db.insert_decision({
        "decision_id": "d1",
        "champion_id": "m1",
        "challenger_id": "m2",
        "action": "promoted",
        "reason": "better sharpe",
        "metrics_comparison": {"sharpe_delta": 0.3},
        "auto_promoted": True,
        "rolled_back": False,
        "created_at": _ts(),
    })
    d = db.get_decision("d1")
    assert d is not None
    assert d["action"] == "promoted"
    assert d["auto_promoted"] is True
    assert d["metrics_comparison"]["sharpe_delta"] == 0.3


def test_list_decisions() -> None:
    db = _make_db()
    for i in range(5):
        db.insert_decision({
            "decision_id": f"d{i}",
            "champion_id": "m1",
            "challenger_id": "m2",
            "action": "promoted",
            "created_at": f"2026-01-0{i + 1}T00:00:00+00:00",
        })
    decisions = db.list_decisions(limit=3)
    assert len(decisions) == 3
    assert decisions[0]["decision_id"] == "d4"  # newest first


def test_update_rollback() -> None:
    db = _make_db()
    db.insert_decision({
        "decision_id": "d1",
        "champion_id": "m1",
        "challenger_id": "m2",
        "action": "promoted",
        "rolled_back": False,
        "created_at": _ts(),
    })
    ts = _ts()
    ok = db.update_rollback("d1", ts)
    assert ok
    d = db.get_decision("d1")
    assert d is not None
    assert d["rolled_back"] is True
    assert d["rolled_back_at"] == ts


# ---------------------------------------------------------------------------
# Model Cards
# ---------------------------------------------------------------------------


def test_upsert_and_get_model_card() -> None:
    db = _make_db()
    now = _ts()
    db.upsert_model_card({
        "card_id": "c1",
        "model_id": "m1",
        "model_name": "TestModel",
        "model_type": "classifier",
        "created_at": now,
        "updated_at": now,
        "performance_metrics": {"sharpe": 1.2},
        "feature_names": ["f1", "f2"],
        "hyperparameters": {"C": 1.0},
    })
    card = db.get_model_card("m1")
    assert card is not None
    assert card["model_name"] == "TestModel"
    assert card["performance_metrics"]["sharpe"] == 1.2
    assert card["feature_names"] == ["f1", "f2"]


def test_upsert_model_card_updates() -> None:
    db = _make_db()
    now = _ts()
    db.upsert_model_card({
        "card_id": "c1",
        "model_id": "m1",
        "model_name": "V1",
        "created_at": now,
        "updated_at": now,
    })
    db.upsert_model_card({
        "card_id": "c2",
        "model_id": "m1",
        "model_name": "V2",
        "created_at": now,
        "updated_at": now,
    })
    card = db.get_model_card("m1")
    assert card is not None
    assert card["model_name"] == "V2"


def test_list_model_cards() -> None:
    db = _make_db()
    for i in range(3):
        db.upsert_model_card({
            "card_id": f"c{i}",
            "model_id": f"m{i}",
            "created_at": _ts(),
            "updated_at": f"2026-01-0{i + 1}T00:00:00+00:00",
        })
    cards = db.list_model_cards()
    assert len(cards) == 3
    assert cards[0]["model_id"] == "m2"  # newest updated_at first


# ---------------------------------------------------------------------------
# Concurrency
# ---------------------------------------------------------------------------


def test_concurrent_audit_inserts() -> None:
    db = _make_db()
    n = 10
    errors: list[Exception] = []

    def _insert(idx: int):
        try:
            db.insert_audit_entry({
                "log_id": str(uuid4()),
                "timestamp": _ts(),
                "event_type": "test",
                "entity_id": f"e{idx}",
            })
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_insert, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert errors == []
    results = db.query_audit_log(limit=200)
    assert len(results) == n
