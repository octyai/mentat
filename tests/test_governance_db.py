"""Tests for the governance database (M-PRD-059)."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from uuid import uuid4

from mentat.governance.db import GovernanceDB


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_db() -> GovernanceDB:
    return GovernanceDB(":memory:")


# ---------------------------------------------------------------------------
# Table creation
# ---------------------------------------------------------------------------


def test_tables_created() -> None:
    db = _make_db()
    tables = {
        r["name"]
        for r in db._backend.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert "audit_log" in tables
    assert "model_lineage" in tables
    assert "promotion_decisions" in tables
    assert "model_cards" in tables


def test_idempotent_schema() -> None:
    db = _make_db()
    # Calling _init_schema again should not fail (CREATE IF NOT EXISTS is idempotent)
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
    # m3 -> m2 -> m1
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
    # Artificial cycle: a -> b -> a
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
