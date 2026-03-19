"""Tests for promoter persistence migration (M-PRD-062)."""

from __future__ import annotations

from mentat.execution.promoter import ModelPromoter, PromotionDecision
from mentat.governance.db import GovernanceDB
from mentat.governance.service import GovernanceService
from tests.test_governance_db import GovernanceMockBackend


def _ab_result(recommendation: str = "promote_challenger") -> dict:
    return {
        "recommendation": recommendation,
        "metric_deltas": {"sharpe": 0.3},
        "stat_results": {"p_value": 0.01},
    }


def _make_promoter_with_governance() -> tuple[ModelPromoter, GovernanceService]:
    db = GovernanceDB(GovernanceMockBackend())
    svc = GovernanceService(db)
    promoter = ModelPromoter(auto_promote=False, governance=svc)
    return promoter, svc


# ---------------------------------------------------------------------------
# Basic persistence
# ---------------------------------------------------------------------------


def test_decision_persisted_to_governance() -> None:
    promoter, svc = _make_promoter_with_governance()
    decision = promoter.evaluate("m1", "m2", _ab_result())
    # Verify in governance DB
    d = svc.get_decision(decision.decision_id)
    assert d is not None
    assert d["action"] == "promoted"
    assert d["champion_id"] == "m1"


def test_multiple_decisions_persisted() -> None:
    promoter, svc = _make_promoter_with_governance()
    promoter.evaluate("m1", "m2", _ab_result())
    promoter.evaluate("m2", "m3", _ab_result("keep_champion"))
    decisions = svc.list_decisions()
    assert len(decisions) == 2


# ---------------------------------------------------------------------------
# Rollback persistence
# ---------------------------------------------------------------------------


def test_rollback_persisted_to_governance() -> None:
    promoter, svc = _make_promoter_with_governance()
    decision = promoter.evaluate("m1", "m2", _ab_result())
    promoter.rollback(decision.decision_id)
    d = svc.get_decision(decision.decision_id)
    assert d is not None
    assert d["rolled_back"] is True
    assert d["rolled_back_at"] is not None


# ---------------------------------------------------------------------------
# Load from governance on init
# ---------------------------------------------------------------------------


def test_load_on_init() -> None:
    db = GovernanceDB(GovernanceMockBackend())
    svc = GovernanceService(db)
    # Pre-populate governance DB
    svc.persist_decision({
        "decision_id": "d1",
        "champion_id": "m1",
        "challenger_id": "m2",
        "action": "promoted",
        "reason": "test",
        "metrics_comparison": {},
        "auto_promoted": False,
        "rolled_back": False,
        "created_at": "2026-01-01T00:00:00+00:00",
    })
    svc.persist_decision({
        "decision_id": "d2",
        "champion_id": "m2",
        "challenger_id": "m3",
        "action": "kept_champion",
        "reason": "test",
        "metrics_comparison": {},
        "auto_promoted": False,
        "rolled_back": False,
        "created_at": "2026-01-02T00:00:00+00:00",
    })

    # Create new promoter — should load from governance
    promoter = ModelPromoter(auto_promote=False, governance=svc)
    history = promoter.get_history(limit=100)
    assert len(history) == 2
    assert history[0]["decision_id"] == "d1"  # oldest first in history
    assert history[1]["decision_id"] == "d2"


# ---------------------------------------------------------------------------
# Without governance (backward compatible)
# ---------------------------------------------------------------------------


def test_works_without_governance() -> None:
    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("m1", "m2", _ab_result())
    assert decision.action == "promoted"
    history = promoter.get_history()
    assert len(history) == 1


def test_rollback_without_governance() -> None:
    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("m1", "m2", _ab_result())
    result = promoter.rollback(decision.decision_id)
    assert result is not None
    assert result.rolled_back is True


# ---------------------------------------------------------------------------
# In-memory + governance consistency
# ---------------------------------------------------------------------------


def test_in_memory_and_governance_consistent() -> None:
    promoter, svc = _make_promoter_with_governance()
    d1 = promoter.evaluate("m1", "m2", _ab_result())
    d2 = promoter.evaluate("m2", "m3", _ab_result("inconclusive"))

    # In-memory
    history = promoter.get_history(limit=100)
    assert len(history) == 2

    # Governance DB
    decisions = svc.list_decisions()
    assert len(decisions) == 2
    decision_ids = {d["decision_id"] for d in decisions}
    assert d1.decision_id in decision_ids
    assert d2.decision_id in decision_ids
