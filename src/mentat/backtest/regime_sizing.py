"""Regime-aware position sizing with drawdown throttle and per-regime Kelly."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class RegimeSizingConfig:
    """Configuration for regime-aware position sizing."""
    # Per-regime multipliers (regime_label -> multiplier)
    regime_multipliers: dict[str, float] = field(default_factory=lambda: {
        "low_vol": 1.5,
        "normal": 1.0,
        "high_vol": 0.5,
        "crisis": 0.2,
    })
    # Drawdown throttle
    drawdown_threshold_pct: float = 10.0  # Start throttling above this drawdown %
    drawdown_max_pct: float = 25.0  # Full throttle (0 size) at this drawdown %
    drawdown_min_multiplier: float = 0.1  # Floor for throttle multiplier
    # Kelly per regime
    use_per_regime_kelly: bool = False
    kelly_fraction: float = 0.5  # Fractional Kelly
    # Vol forecasting
    use_vol_forecast: bool = False
    vol_weight: float = 0.3  # Weight for vol-based adjustment


class DrawdownThrottle:
    """Graduated position size throttle based on current drawdown."""

    def __init__(self, config: RegimeSizingConfig) -> None:
        self.config = config
        self._peak_equity = 0.0

    def update(self, equity: float) -> None:
        """Update peak equity tracker."""
        if equity > self._peak_equity:
            self._peak_equity = equity

    def get_multiplier(self, current_equity: float) -> float:
        """Get throttle multiplier based on current drawdown.

        Returns 1.0 when no drawdown, graduates down to min_multiplier
        as drawdown approaches max_pct.
        """
        if self._peak_equity <= 0:
            return 1.0

        drawdown_pct = ((self._peak_equity - current_equity) / self._peak_equity) * 100.0

        if drawdown_pct <= self.config.drawdown_threshold_pct:
            return 1.0

        if drawdown_pct >= self.config.drawdown_max_pct:
            return self.config.drawdown_min_multiplier

        # Linear interpolation between threshold and max
        range_pct = self.config.drawdown_max_pct - self.config.drawdown_threshold_pct
        if range_pct <= 0:
            return self.config.drawdown_min_multiplier

        progress = (drawdown_pct - self.config.drawdown_threshold_pct) / range_pct
        return max(
            self.config.drawdown_min_multiplier,
            1.0 - progress * (1.0 - self.config.drawdown_min_multiplier),
        )

    def reset(self) -> None:
        """Reset peak equity."""
        self._peak_equity = 0.0


class RegimePositionSizer:
    """Position sizing that adapts to market regime and drawdown state."""

    def __init__(self, config: RegimeSizingConfig | None = None) -> None:
        self.config = config or RegimeSizingConfig()
        self._throttle = DrawdownThrottle(self.config)
        self._per_regime_kelly: dict[str, float] = {}
        self._regime_trades: dict[str, list[float]] = {}

    def compute_size(
        self,
        base_size: float,
        regime: str,
        current_equity: float,
        fill_price: float,
    ) -> float:
        """Compute regime-adjusted position size.

        Applies: regime_multiplier * drawdown_throttle * (optional kelly adjustment).
        """
        # 1. Regime multiplier
        regime_mult = self.config.regime_multipliers.get(
            regime, self.config.regime_multipliers.get("normal", 1.0)
        )

        # 2. Drawdown throttle
        self._throttle.update(current_equity)
        dd_mult = self._throttle.get_multiplier(current_equity)

        # 3. Per-regime Kelly (optional)
        kelly_mult = 1.0
        if self.config.use_per_regime_kelly and regime in self._per_regime_kelly:
            kelly_mult = self._per_regime_kelly[regime]

        final_size = base_size * regime_mult * dd_mult * kelly_mult
        return max(0.0, final_size)

    def record_trade(self, regime: str, pnl: float) -> None:
        """Record a trade PnL for per-regime Kelly calculation."""
        if regime not in self._regime_trades:
            self._regime_trades[regime] = []
        self._regime_trades[regime].append(pnl)

    def update_per_regime_kelly(self) -> dict[str, float]:
        """Recompute Kelly fraction per regime from recorded trades."""
        for regime, pnls in self._regime_trades.items():
            if len(pnls) < 10:
                continue
            wins = [p for p in pnls if p > 0]
            losses = [p for p in pnls if p < 0]
            if not wins or not losses:
                self._per_regime_kelly[regime] = self.config.kelly_fraction
                continue
            win_rate = len(wins) / len(pnls)
            avg_win = np.mean(wins)
            avg_loss = abs(np.mean(losses))
            if avg_loss < 1e-10:
                self._per_regime_kelly[regime] = self.config.kelly_fraction
                continue
            win_loss_ratio = avg_win / avg_loss
            kelly_full = win_rate - (1 - win_rate) / win_loss_ratio
            self._per_regime_kelly[regime] = max(0.0, kelly_full * self.config.kelly_fraction)

        return dict(self._per_regime_kelly)

    def get_vol_adjusted_multiplier(
        self,
        regime: str,
        vol_forecast: float | None = None,
        historical_vol: float | None = None,
    ) -> float:
        """Get vol-forecast-adjusted regime multiplier.

        Blends regime multiplier with vol forecast when available.
        """
        base_mult = self.config.regime_multipliers.get(regime, 1.0)

        if not self.config.use_vol_forecast or vol_forecast is None or historical_vol is None:
            return base_mult

        if historical_vol < 1e-10:
            return base_mult

        vol_ratio = historical_vol / max(vol_forecast, 1e-10)  # Higher vol_forecast -> smaller multiplier
        vol_mult = min(2.0, max(0.1, vol_ratio))

        # Blend
        w = self.config.vol_weight
        return base_mult * ((1 - w) + w * vol_mult)

    def get_sizing_summary(self) -> dict[str, Any]:
        """Get summary of position sizing state."""
        return {
            "regime_multipliers": dict(self.config.regime_multipliers),
            "per_regime_kelly": dict(self._per_regime_kelly),
            "regime_trade_counts": {k: len(v) for k, v in self._regime_trades.items()},
            "drawdown_threshold_pct": self.config.drawdown_threshold_pct,
            "drawdown_max_pct": self.config.drawdown_max_pct,
            "use_per_regime_kelly": self.config.use_per_regime_kelly,
            "use_vol_forecast": self.config.use_vol_forecast,
        }

    def reset(self) -> None:
        """Reset all state."""
        self._throttle.reset()
        self._per_regime_kelly.clear()
        self._regime_trades.clear()
