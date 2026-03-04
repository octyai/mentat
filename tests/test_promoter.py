# Tests for Model Promotion Pipeline (M-PRD-050).

from __future__ import annotations

import threading
from typing import Any

import pytest


# ── Mock registry for promotion tests ──

class MockRegistry:
    def __init__(self) -> None:
        self.roles: dict[str, str] = {}

    def scan(self) -> None:
        pass

    def set_ab_role(self, strategy_id: str, role: str) -> None:
        self.roles[strategy_id] = role


class FailingRegistry:
    """Registry that raises on set_ab_role."""
    def scan(self) -> None:
        pass

    def set_ab_role(self, strategy_id: str, role: str) -> None:
        raise RuntimeError("Registry unavailable")


# ── Helper to build A/B result dicts ──

def _ab_result(
    recommendation: str = "promote_challenger",
    metric_deltas: dict[str, float] | None = None,
    stat_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "recommendation": recommendation,
        "metric_deltas": metric_deltas or {},
        "stat_results": stat_results or {},
    }


# ── PromotionDecision tests ──

def test_promotion_decision_to_dict():
    from mentat.execution.promoter import PromotionDecision

    d = PromotionDecision(
        decision_id="d-1",
        champion_id="champ-a",
        challenger_id="chall-b",
        action="promoted",
        reason="Challenger won",
        metrics_comparison={"recommendation": "promote_challenger"},
        auto_promoted=True,
    )
    result = d.to_dict()
    assert result["decision_id"] == "d-1"
    assert result["champion_id"] == "champ-a"
    assert result["challenger_id"] == "chall-b"
    assert result["action"] == "promoted"
    assert result["reason"] == "Challenger won"
    assert result["auto_promoted"] is True
    assert result["rolled_back"] is False
    assert "rolled_back_at" not in result  # None -> omitted


def test_promotion_decision_defaults():
    from mentat.execution.promoter import PromotionDecision

    d = PromotionDecision(
        decision_id="d-2",
        champion_id="c1",
        challenger_id="c2",
        action="inconclusive",
        reason="Unclear",
    )
    assert d.metrics_comparison == {}
    assert d.auto_promoted is False
    assert d.rolled_back is False
    assert d.rolled_back_at is None
    assert isinstance(d.created_at, str)
    assert len(d.created_at) > 0


# ── ModelPromoter.evaluate tests ──

def test_promoter_evaluate_promote():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("champ", "chall", _ab_result("promote_challenger"))
    assert decision.action == "promoted"
    assert "auto-promote disabled" in decision.reason


def test_promoter_evaluate_keep():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("champ", "chall", _ab_result("keep_champion"))
    assert decision.action == "kept_champion"
    assert decision.auto_promoted is False


def test_promoter_evaluate_inconclusive():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("champ", "chall", _ab_result("inconclusive"))
    assert decision.action == "inconclusive"
    assert "conservative" in decision.reason.lower()


def test_promoter_evaluate_no_result():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("champ", "chall", None)
    assert decision.action == "error"
    assert "No A/B test result" in decision.reason


def test_promoter_evaluate_with_metrics():
    from mentat.execution.promoter import ModelPromoter

    deltas = {"net_pnl": 150.0, "sharpe_ratio": 0.3}
    stats = {"net_pnl": {"p_value": 0.01, "significant": True}}
    ab = _ab_result("promote_challenger", metric_deltas=deltas, stat_results=stats)

    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("champ", "chall", ab)
    assert decision.action == "promoted"
    assert decision.metrics_comparison["metric_deltas"] == deltas
    assert decision.metrics_comparison["stat_results"] == stats
    assert decision.metrics_comparison["recommendation"] == "promote_challenger"


def test_promoter_auto_promote_disabled():
    from mentat.execution.promoter import ModelPromoter

    registry = MockRegistry()
    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("champ", "chall", _ab_result("promote_challenger"), registry=registry)
    assert decision.action == "promoted"
    assert decision.auto_promoted is False
    # Registry should NOT have been touched
    assert registry.roles == {}


def test_promoter_auto_promote_enabled():
    from mentat.execution.promoter import ModelPromoter

    registry = MockRegistry()
    promoter = ModelPromoter(auto_promote=True)
    decision = promoter.evaluate("champ", "chall", _ab_result("promote_challenger"), registry=registry)
    assert decision.action == "promoted"
    assert decision.auto_promoted is True
    # Registry should have swapped roles
    assert registry.roles["chall"] == "champion"
    assert registry.roles["champ"] == "none"


def test_promoter_auto_promote_registry_failure():
    from mentat.execution.promoter import ModelPromoter

    registry = FailingRegistry()
    promoter = ModelPromoter(auto_promote=True)
    decision = promoter.evaluate("champ", "chall", _ab_result("promote_challenger"), registry=registry)
    assert decision.action == "error"
    assert "Auto-promotion failed" in decision.reason
    assert decision.auto_promoted is False


# ── ModelPromoter.rollback tests ──

def test_promoter_rollback():
    from mentat.execution.promoter import ModelPromoter

    registry = MockRegistry()
    promoter = ModelPromoter(auto_promote=True)
    decision = promoter.evaluate("champ", "chall", _ab_result("promote_challenger"), registry=registry)
    assert decision.auto_promoted is True

    # Rollback
    rolled = promoter.rollback(decision.decision_id, registry=registry)
    assert rolled is not None
    assert rolled.rolled_back is True
    assert rolled.rolled_back_at is not None
    # Registry should now have the old champion restored
    assert registry.roles["champ"] == "champion"
    assert registry.roles["chall"] == "none"


def test_promoter_rollback_missing():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    result = promoter.rollback("nonexistent-id")
    assert result is None


def test_promoter_rollback_already():
    from mentat.execution.promoter import ModelPromoter

    registry = MockRegistry()
    promoter = ModelPromoter(auto_promote=True)
    decision = promoter.evaluate("champ", "chall", _ab_result("promote_challenger"), registry=registry)

    # First rollback
    rolled1 = promoter.rollback(decision.decision_id, registry=registry)
    assert rolled1 is not None
    assert rolled1.rolled_back is True

    # Second rollback should return same decision without re-applying
    rolled2 = promoter.rollback(decision.decision_id, registry=registry)
    assert rolled2 is not None
    assert rolled2.rolled_back is True
    assert rolled2.rolled_back_at == rolled1.rolled_back_at


# ── ModelPromoter.get_history / get_decision tests ──

def test_promoter_get_history():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    promoter.evaluate("c1", "c2", _ab_result("promote_challenger"))
    promoter.evaluate("c3", "c4", _ab_result("keep_champion"))
    promoter.evaluate("c5", "c6", _ab_result("inconclusive"))

    history = promoter.get_history()
    assert len(history) == 3
    assert history[0]["action"] == "promoted"
    assert history[1]["action"] == "kept_champion"
    assert history[2]["action"] == "inconclusive"

    # Test limit
    limited = promoter.get_history(limit=2)
    assert len(limited) == 2
    # Should return the last 2
    assert limited[0]["action"] == "kept_champion"
    assert limited[1]["action"] == "inconclusive"


def test_promoter_get_decision():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    decision = promoter.evaluate("c1", "c2", _ab_result("promote_challenger"))
    result = promoter.get_decision(decision.decision_id)
    assert result is not None
    assert result["decision_id"] == decision.decision_id
    assert result["action"] == "promoted"


def test_promoter_get_decision_missing():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    result = promoter.get_decision("unknown-id")
    assert result is None


# ── Thread safety ──

def test_promoter_thread_safety():
    from mentat.execution.promoter import ModelPromoter

    promoter = ModelPromoter(auto_promote=False)
    errors: list[Exception] = []

    def _evaluate(idx: int) -> None:
        try:
            ab = _ab_result("promote_challenger", metric_deltas={"net_pnl": float(idx)})
            decision = promoter.evaluate(f"champ-{idx}", f"chall-{idx}", ab)
            assert decision.action == "promoted"
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=_evaluate, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == [], f"Thread errors: {errors}"
    history = promoter.get_history(limit=100)
    assert len(history) == 20
