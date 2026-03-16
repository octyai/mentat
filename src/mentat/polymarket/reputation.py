# Leader reputation model: EWMA with regime-conditional decay.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ReputationConfig:
    """Configuration for reputation decay model."""

    alpha_calm: float = 0.05
    alpha_transition: float = 0.10
    alpha_crisis: float = 0.20
    min_observations: int = 3
    history_limit: int = 90
    trend_window: int = 7
    w_quality: float = 0.50
    w_alpha: float = 0.30
    w_execution: float = 0.20


@dataclass
class LeaderReputation:
    """Temporal reputation score for a leader."""

    leader_address: str
    reputation_score: float  # 0-100 (EWMA output)
    quality_score: float  # latest point-in-time quality
    reputation_grade: str  # A-F
    trend: str  # "rising", "stable", "declining"
    trend_slope: float  # regression slope over last N observations
    decay_rate: float  # current alpha (regime-dependent)
    regime_at_update: str | None
    n_observations: int
    last_updated: str
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "leader_address": self.leader_address,
            "reputation_score": self.reputation_score,
            "quality_score": self.quality_score,
            "reputation_grade": self.reputation_grade,
            "trend": self.trend,
            "trend_slope": self.trend_slope,
            "decay_rate": self.decay_rate,
            "regime_at_update": self.regime_at_update,
            "n_observations": self.n_observations,
            "last_updated": self.last_updated,
            "history": self.history,
        }


def _score_to_grade(score: float) -> str:
    if score >= 80:
        return "A"
    elif score >= 65:
        return "B"
    elif score >= 50:
        return "C"
    elif score >= 35:
        return "D"
    return "F"


def _classify_trend(slope: float) -> str:
    if slope > 2.0:
        return "rising"
    elif slope < -2.0:
        return "declining"
    return "stable"


class ReputationEngine:
    """EWMA reputation engine with regime-conditional decay."""

    def __init__(self, config: ReputationConfig | None = None) -> None:
        self.config = config or ReputationConfig()
        # In-memory state: {address: LeaderReputation}
        self._state: dict[str, LeaderReputation] = {}
        # History buffer: {address: [(score, quality, observation, decay, regime, ts)]}
        self._history: dict[str, list[dict[str, Any]]] = {}

    def get_decay_rate(self, regime: str | None) -> float:
        """Return decay rate conditioned on volatility regime."""
        if regime is None:
            return self.config.alpha_transition
        regime_lower = regime.lower()
        if regime_lower in ("calm", "low", "stable"):
            return self.config.alpha_calm
        elif regime_lower in ("crisis", "high", "volatile"):
            return self.config.alpha_crisis
        return self.config.alpha_transition

    def compute_observation(
        self,
        quality_score: float,
        attribution_alpha: float | None = None,
        execution_win_rate: float | None = None,
    ) -> float:
        """Blend observation from quality, attribution alpha, and execution win rate.

        When attribution data is unavailable, falls back to quality_score alone.
        """
        if attribution_alpha is not None and execution_win_rate is not None:
            # Normalize attribution_alpha to 0-100 scale
            alpha_score = max(0.0, min(100.0, attribution_alpha))
            exec_score = max(0.0, min(100.0, execution_win_rate * 100))
            return (
                self.config.w_quality * quality_score
                + self.config.w_alpha * alpha_score
                + self.config.w_execution * exec_score
            )
        return quality_score

    def compute_trend(self, scores: list[float]) -> tuple[str, float]:
        """Compute trend classification and slope via OLS on recent observations.

        Returns (trend_label, slope).
        """
        window = self.config.trend_window
        recent = scores[-window:] if len(scores) > window else scores

        if len(recent) < 2:
            return "stable", 0.0

        x = np.arange(len(recent), dtype=float)
        y = np.array(recent, dtype=float)

        # OLS: slope = cov(x,y) / var(x)
        x_mean = x.mean()
        y_mean = y.mean()
        var_x = ((x - x_mean) ** 2).sum()
        if var_x < 1e-12:
            return "stable", 0.0

        slope = float(((x - x_mean) * (y - y_mean)).sum() / var_x)
        return _classify_trend(slope), round(slope, 4)

    def update(
        self,
        leader_address: str,
        quality_score: float,
        regime: str | None = None,
        attribution_alpha: float | None = None,
        execution_win_rate: float | None = None,
    ) -> LeaderReputation:
        """Update reputation for a leader with a new observation.

        Args:
            leader_address: Leader wallet address.
            quality_score: Latest point-in-time quality score (0-100).
            regime: Current volatility regime label (calm/transition/crisis).
            attribution_alpha: Normalized leader alpha from attribution (0-100).
            execution_win_rate: Recent win rate on settled trades (0-1).

        Returns:
            Updated LeaderReputation.
        """
        alpha = self.get_decay_rate(regime)
        observation = self.compute_observation(
            quality_score, attribution_alpha, execution_win_rate,
        )

        now = _now_iso()

        existing = self._state.get(leader_address)
        if existing is None:
            # First observation: reputation = observation
            rep_score = observation
            n_obs = 1
        else:
            # EWMA: reputation(t) = alpha * observation(t) + (1 - alpha) * reputation(t-1)
            rep_score = alpha * observation + (1 - alpha) * existing.reputation_score
            n_obs = existing.n_observations + 1

        rep_score = round(max(0.0, min(100.0, rep_score)), 1)

        # Record history
        if leader_address not in self._history:
            self._history[leader_address] = []

        snapshot = {
            "ts": now,
            "reputation_score": rep_score,
            "quality_score": quality_score,
            "observation": round(observation, 1),
            "decay_rate": alpha,
            "regime": regime,
        }
        self._history[leader_address].append(snapshot)

        # Trim history to limit
        if len(self._history[leader_address]) > self.config.history_limit:
            self._history[leader_address] = self._history[leader_address][
                -self.config.history_limit :
            ]

        # Compute trend from reputation score history
        score_series = [h["reputation_score"] for h in self._history[leader_address]]
        trend, slope = self.compute_trend(score_series)

        grade = _score_to_grade(rep_score)

        reputation = LeaderReputation(
            leader_address=leader_address,
            reputation_score=rep_score,
            quality_score=quality_score,
            reputation_grade=grade,
            trend=trend,
            trend_slope=slope,
            decay_rate=alpha,
            regime_at_update=regime,
            n_observations=n_obs,
            last_updated=now,
            history=self._history[leader_address][-self.config.history_limit :],
        )

        self._state[leader_address] = reputation

        # Prometheus gauge
        try:
            from mentat.api.prometheus import LEADER_REPUTATION_SCORE
            LEADER_REPUTATION_SCORE.labels(leader_address=leader_address).set(rep_score)
        except Exception:
            pass

        logger.info(
            "reputation update: addr=%s score=%.1f grade=%s trend=%s slope=%.2f alpha=%.2f",
            leader_address, rep_score, grade, trend, slope, alpha,
        )

        return reputation

    def get(self, leader_address: str) -> LeaderReputation | None:
        """Get current reputation for a leader, or None if not tracked."""
        return self._state.get(leader_address)

    def list_all(self) -> list[LeaderReputation]:
        """List all tracked leader reputations."""
        return list(self._state.values())

    def load_from_db(self, db: Any) -> None:
        """Load all reputations and histories from a ReputationDB."""
        for rep_dict in db.list_all():
            addr = rep_dict["leader_address"]
            history = db.get_history(addr, limit=self.config.history_limit)

            self._history[addr] = history
            self._state[addr] = LeaderReputation(
                leader_address=addr,
                reputation_score=rep_dict["reputation_score"],
                quality_score=rep_dict["quality_score"],
                reputation_grade=rep_dict["reputation_grade"],
                trend=rep_dict["trend"],
                trend_slope=rep_dict["trend_slope"],
                decay_rate=rep_dict["decay_rate"],
                regime_at_update=rep_dict.get("regime_at_update"),
                n_observations=rep_dict["n_observations"],
                last_updated=rep_dict["last_updated"],
                history=history,
            )

    def save_to_db(self, db: Any) -> None:
        """Persist all reputations and histories to a ReputationDB."""
        for addr, rep in self._state.items():
            db.save(rep)
            # History is saved incrementally in db.save()
