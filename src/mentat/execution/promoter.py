"""Model promotion pipeline: auto-evaluate challenger vs champion.

Decides whether a challenger model should replace the champion
based on A/B test results, with audit trail and rollback support.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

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


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class PromotionDecision:
    """Record of a promotion evaluation."""
    decision_id: str
    champion_id: str
    challenger_id: str
    action: str  # "promoted" | "kept_champion" | "inconclusive" | "error"
    reason: str
    metrics_comparison: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_now_iso)
    auto_promoted: bool = False  # Whether auto-promotion was applied
    rolled_back: bool = False
    rolled_back_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "decision_id": self.decision_id,
            "champion_id": self.champion_id,
            "challenger_id": self.challenger_id,
            "action": self.action,
            "reason": self.reason,
            "metrics_comparison": self.metrics_comparison,
            "created_at": self.created_at,
            "auto_promoted": self.auto_promoted,
            "rolled_back": self.rolled_back,
        }
        if self.rolled_back_at:
            d["rolled_back_at"] = self.rolled_back_at
        return d


class ModelPromoter:
    """Evaluate challenger vs champion models and manage promotions.

    Decision logic:
    1. Run A/B test (or use existing results)
    2. If recommendation is "promote_challenger" and statistically significant -> promote
    3. If "keep_champion" -> keep
    4. If "inconclusive" -> keep (conservative)

    Auto-promote can be toggled via MENTAT_AUTO_PROMOTE env var.
    """

    def __init__(self, *, auto_promote: bool | None = None, governance: Any | None = None) -> None:
        if auto_promote is None:
            self._auto_promote = os.environ.get("MENTAT_AUTO_PROMOTE", "").lower() in ("1", "true", "yes")
        else:
            self._auto_promote = auto_promote
        self._lock = threading.Lock()
        self._history: list[PromotionDecision] = []
        self._governance = governance
        # Load existing decisions from governance DB on init
        if governance is not None:
            self._load_from_governance()

    def _load_from_governance(self) -> None:
        """Load existing decisions from governance DB into in-memory history."""
        try:
            decisions = self._governance.list_decisions(limit=1000)
            for d in reversed(decisions):  # oldest first
                self._history.append(PromotionDecision(
                    decision_id=d["decision_id"],
                    champion_id=d["champion_id"],
                    challenger_id=d["challenger_id"],
                    action=d["action"],
                    reason=d.get("reason", ""),
                    metrics_comparison=d.get("metrics_comparison", {}),
                    created_at=d["created_at"],
                    auto_promoted=d.get("auto_promoted", False),
                    rolled_back=d.get("rolled_back", False),
                    rolled_back_at=d.get("rolled_back_at"),
                ))
            logger.info("loaded %d promotion decisions from governance DB", len(self._history))
        except Exception as e:
            logger.warning("failed to load promotion decisions from governance: %s", e)

    def _persist_decision(self, decision: PromotionDecision) -> None:
        """Write-behind: persist decision to governance DB."""
        if self._governance is None:
            return
        try:
            self._governance.persist_decision(decision.to_dict())
        except Exception as e:
            logger.warning("failed to persist promotion decision: %s", e)

    @property
    def auto_promote_enabled(self) -> bool:
        return self._auto_promote

    def evaluate(
        self,
        champion_id: str,
        challenger_id: str,
        ab_test_result: dict[str, Any] | None = None,
        *,
        registry: Any | None = None,
    ) -> PromotionDecision:
        """Evaluate whether to promote challenger over champion.

        Args:
            champion_id: Current champion model/strategy ID.
            challenger_id: Challenger model/strategy ID.
            ab_test_result: Pre-computed A/B test result dict. Must contain
                'recommendation' key with value "promote_challenger",
                "keep_champion", or "inconclusive".
            registry: Optional StrategyRegistry for applying promotion.

        Returns:
            PromotionDecision with action and audit trail.
        """
        decision_id = str(uuid4())

        if ab_test_result is None:
            return PromotionDecision(
                decision_id=decision_id,
                champion_id=champion_id,
                challenger_id=challenger_id,
                action="error",
                reason="No A/B test result provided",
            )

        recommendation = ab_test_result.get("recommendation", "inconclusive")
        metrics = ab_test_result.get("metric_deltas", {})
        stat_results = ab_test_result.get("stat_results", {})

        # Decision logic
        if recommendation == "promote_challenger":
            action = "promoted"
            reason = "Challenger outperformed champion with statistical significance"

            # Apply promotion if auto-promote is enabled and registry is available
            if self._auto_promote and registry:
                try:
                    self._apply_promotion(registry, champion_id, challenger_id)
                    auto_promoted = True
                    logger.info("auto-promoted challenger=%s over champion=%s", challenger_id, champion_id)
                except Exception as e:
                    action = "error"
                    reason = f"Auto-promotion failed: {e}"
                    auto_promoted = False
                    logger.warning("auto-promotion failed: %s", e)
            else:
                auto_promoted = False
                if not self._auto_promote:
                    reason += " (auto-promote disabled; manual action required)"
        elif recommendation == "keep_champion":
            action = "kept_champion"
            reason = "Champion maintained advantage or challenger did not improve significantly"
            auto_promoted = False
        else:
            action = "inconclusive"
            reason = "Results inconclusive; keeping champion (conservative)"
            auto_promoted = False

        decision = PromotionDecision(
            decision_id=decision_id,
            champion_id=champion_id,
            challenger_id=challenger_id,
            action=action,
            reason=reason,
            metrics_comparison={
                "recommendation": recommendation,
                "metric_deltas": metrics,
                "stat_results": stat_results,
            },
            auto_promoted=auto_promoted,
        )

        with self._lock:
            self._history.append(decision)

        self._persist_decision(decision)

        _try_emit("promotion.decided", {
            "decision_id": decision_id,
            "champion_id": champion_id,
            "challenger_id": challenger_id,
            "action": action,
            "auto_promoted": auto_promoted,
        })
        logger.info("promotion decision=%s champion=%s challenger=%s action=%s",
                     decision_id, champion_id, challenger_id, action)
        return decision

    def rollback(self, decision_id: str, *, registry: Any | None = None) -> PromotionDecision | None:
        """Rollback a promotion decision.

        If the decision was auto-promoted, swaps the roles back.

        Args:
            decision_id: Decision to rollback.
            registry: Optional StrategyRegistry for applying rollback.

        Returns:
            Updated PromotionDecision or None if not found.
        """
        with self._lock:
            decision = None
            for d in self._history:
                if d.decision_id == decision_id:
                    decision = d
                    break

        if decision is None:
            return None

        if decision.rolled_back:
            return decision  # Already rolled back

        if decision.auto_promoted and registry:
            try:
                # Swap roles back
                self._apply_promotion(registry, decision.challenger_id, decision.champion_id)
                logger.info("rollback applied: restored champion=%s", decision.champion_id)
            except Exception as e:
                logger.warning("rollback failed: %s", e)

        with self._lock:
            decision.rolled_back = True
            decision.rolled_back_at = _now_iso()

        if self._governance is not None:
            try:
                self._governance.update_rollback(decision.decision_id, decision.rolled_back_at)
            except Exception as e:
                logger.warning("failed to persist rollback: %s", e)

        _try_emit("promotion.rolled_back", {
            "decision_id": decision_id,
            "champion_id": decision.champion_id,
            "challenger_id": decision.challenger_id,
        })
        return decision

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get promotion decision history."""
        with self._lock:
            return [d.to_dict() for d in self._history[-limit:]]

    def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        """Get a specific promotion decision."""
        with self._lock:
            for d in self._history:
                if d.decision_id == decision_id:
                    return d.to_dict()
        return None

    def _apply_promotion(self, registry: Any, old_champion_id: str, new_champion_id: str) -> None:
        """Apply promotion in the strategy registry.

        Sets the new champion's role to "champion" and the old champion's to "none".
        """
        try:
            registry.scan()
            registry.set_ab_role(new_champion_id, "champion")
            registry.set_ab_role(old_champion_id, "none")
        except Exception:
            # If registry methods fail, propagate
            raise
