# Red flag detection pipeline for leader candidates.
#
# Each detector returns a list of flag strings. A wallet accumulates flags
# from all detectors, then gets classified as passing / flagged / filtered.

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from typing import Any

from mentat.polymarket.crawler_config import (
    INACTIVE_DAYS,
    SPREAD_BOT_TRADES_PER_DAY,
    SPREAD_BOT_WIN_RATE,
    VOLATILE_DRAWDOWN_THRESHOLD,
)

logger = logging.getLogger(__name__)


@dataclass
class RedFlagResult:
    """Aggregated red flag result for one candidate."""

    flags: list[str]
    status: str  # "passing", "flagged", "filtered"
    score_penalty: float  # multiplicative penalty (0.0–1.0, where 1.0 = no penalty)

    def to_dict(self) -> dict[str, Any]:
        return {
            "flags": self.flags,
            "status": self.status,
            "score_penalty": round(self.score_penalty, 2),
        }


def detect_red_flags(
    *,
    win_rate: float,
    trades_per_day: float,
    max_single_win_pnl: float,
    total_pnl: float,
    last_trade_ts_secs: int,
    now_ts_secs: int,
    max_drawdown_pct: float,
) -> RedFlagResult:
    """Run all red flag detectors on a candidate.

    Args:
        win_rate: 0.0–1.0.
        trades_per_day: average trades per day.
        max_single_win_pnl: largest single winning position PnL.
        total_pnl: total realized PnL.
        last_trade_ts_secs: timestamp of most recent trade (epoch seconds).
        now_ts_secs: current time (epoch seconds).
        max_drawdown_pct: max drawdown as fraction (0.15 = 15%).
    """
    flags: list[str] = []

    # 1. Spread farmer: 99% win rate + 50+ trades/day
    if win_rate >= SPREAD_BOT_WIN_RATE and trades_per_day >= SPREAD_BOT_TRADES_PER_DAY:
        flags.append("spread_bot_activity")

    # 2. One-hit wonder: single win dominates total PnL
    if total_pnl > 0:
        one_hit_ratio = max_single_win_pnl / total_pnl if total_pnl > 1e-10 else 0.0
        if one_hit_ratio > 0.60:
            flags.append("event_driven_spike")

    # 2b. Dormant profitable: no trades in 30+ days while profitable
    if total_pnl > 0:
        days_since_last = (now_ts_secs - last_trade_ts_secs) / 86400.0 if last_trade_ts_secs > 0 else 999
        if days_since_last > 30:
            flags.append("dormant_profitable")

    # 3. Volatile drawdown: max peak-to-trough > 40%
    if max_drawdown_pct > VOLATILE_DRAWDOWN_THRESHOLD:
        flags.append("volatile_drawdown")

    # 5. Recency decay: no trades in 14 days
    if last_trade_ts_secs > 0:
        days_inactive = (now_ts_secs - last_trade_ts_secs) / 86400.0
        if days_inactive > INACTIVE_DAYS:
            flags.append("inactive")

    # Deduplicate flags
    flags = list(dict.fromkeys(flags))

    # Determine status and penalty
    status, penalty = _classify_flags(flags)

    return RedFlagResult(flags=flags, status=status, score_penalty=penalty)


def summarize_red_flags(results: list[RedFlagResult]) -> dict[str, int]:
    """Aggregate red flag counts across all candidates."""
    counts: Counter[str] = Counter()
    for r in results:
        for flag in r.flags:
            if flag == "spread_bot_activity":
                counts["spread_farmers"] += 1
            elif flag == "event_driven_spike":
                counts["event_driven"] += 1
            elif flag == "volatile_drawdown":
                counts["volatile_drawdown"] += 1
            elif flag == "inactive":
                counts["inactive"] += 1
            elif flag == "dormant_profitable":
                counts["dormant_profitable"] += 1
    return {
        "spread_farmers": counts.get("spread_farmers", 0),
        "event_driven": counts.get("event_driven", 0),
        "volatile_drawdown": counts.get("volatile_drawdown", 0),
        "inactive": counts.get("inactive", 0),
        "dormant_profitable": counts.get("dormant_profitable", 0),
    }


def _classify_flags(flags: list[str]) -> tuple[str, float]:
    """Determine status and score penalty from flag list.

    Status:
    - "passing": no flags
    - "flagged": has flags but still reviewable (spread bots, volatile drawdown)
    - "filtered": hard-reject flags (event_driven, dormant_profitable)

    Score penalty is multiplicative (1.0 = no penalty, 0.0 = full penalty).
    """
    if not flags:
        return "passing", 1.0

    # Hard filters — these candidates are rejected
    hard_filters = {"event_driven_spike", "dormant_profitable"}
    if hard_filters & set(flags):
        return "filtered", 0.0

    # Soft flags — reviewable, with score penalty
    penalty = 1.0
    if "spread_bot_activity" in flags:
        penalty *= 0.5
    if "volatile_drawdown" in flags:
        penalty *= 0.7
    if "inactive" in flags:
        penalty *= 0.7

    return "flagged", penalty
