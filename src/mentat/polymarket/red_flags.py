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
    ILLIQUID_MARKET_USD,
    ILLIQUID_OI_SHARE,
    INACTIVE_DAYS,
    SPREAD_BOT_TRADES_PER_DAY,
    SPREAD_BOT_WIN_RATE,
    VOLATILE_DRAWDOWN_THRESHOLD,
    WASH_TRADE_WINDOW_SECS,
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
    median_market_liquidity_usd: float,
    max_position_oi_share: float,
    trades: list[dict[str, Any]] | None = None,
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
        median_market_liquidity_usd: median liquidity of traded markets.
        max_position_oi_share: largest position as fraction of market OI.
        trades: raw trade list for wash-trade detection (optional).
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

    # 3. Exit liquidity trap: illiquid markets or oversized positions
    if median_market_liquidity_usd < ILLIQUID_MARKET_USD:
        flags.append("illiquid_market_risk")
    if max_position_oi_share > ILLIQUID_OI_SHARE:
        flags.append("illiquid_market_risk")

    # 4. Volatile drawdown: max peak-to-trough > 40%
    if max_drawdown_pct > VOLATILE_DRAWDOWN_THRESHOLD:
        flags.append("volatile_drawdown")

    # 5. Recency decay: no trades in 14 days
    if last_trade_ts_secs > 0:
        days_inactive = (now_ts_secs - last_trade_ts_secs) / 86400.0
        if days_inactive > INACTIVE_DAYS:
            flags.append("inactive")

    # 6. Wash trading: same wallet on both sides within 60s
    if trades:
        wash_flags = _detect_wash_trades(trades)
        flags.extend(wash_flags)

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
            elif flag == "illiquid_market_risk":
                counts["illiquid_markets"] += 1
            elif flag == "volatile_drawdown":
                counts["volatile_drawdown"] += 1
            elif flag == "inactive":
                counts["inactive"] += 1
            elif flag == "wash_trading":
                counts["wash_trading"] += 1
            elif flag == "dormant_profitable":
                counts["dormant_profitable"] += 1
    return {
        "spread_farmers": counts.get("spread_farmers", 0),
        "event_driven": counts.get("event_driven", 0),
        "illiquid_markets": counts.get("illiquid_markets", 0),
        "volatile_drawdown": counts.get("volatile_drawdown", 0),
        "inactive": counts.get("inactive", 0),
        "wash_trading": counts.get("wash_trading", 0),
        "dormant_profitable": counts.get("dormant_profitable", 0),
    }


def _detect_wash_trades(trades: list[dict[str, Any]]) -> list[str]:
    """Detect wash trading: same market, opposite sides within WASH_TRADE_WINDOW_SECS."""
    # Group trades by market (condition_id)
    by_market: dict[str, list[tuple[int, str]]] = {}
    for t in trades:
        cid = t.get("conditionId", t.get("condition_id", ""))
        if not cid:
            continue
        ts = t.get("timestamp", 0)
        if isinstance(ts, str):
            try:
                ts = int(ts)
            except ValueError:
                continue
        if ts > 1_000_000_000_000:
            ts = ts // 1000
        side = str(t.get("side", "")).upper()
        if side and ts > 0:
            by_market.setdefault(cid, []).append((ts, side))

    for cid, entries in by_market.items():
        entries.sort(key=lambda x: x[0])
        for i in range(len(entries) - 1):
            ts_a, side_a = entries[i]
            ts_b, side_b = entries[i + 1]
            if side_a != side_b and (ts_b - ts_a) <= WASH_TRADE_WINDOW_SECS:
                return ["wash_trading"]

    return []


def _classify_flags(flags: list[str]) -> tuple[str, float]:
    """Determine status and score penalty from flag list.

    Status:
    - "passing": no flags
    - "flagged": has flags but still reviewable (spread bots, volatile drawdown)
    - "filtered": hard-reject flags (event_driven, illiquid, wash_trading)

    Score penalty is multiplicative (1.0 = no penalty, 0.0 = full penalty).
    """
    if not flags:
        return "passing", 1.0

    # Hard filters — these candidates are rejected
    hard_filters = {"event_driven_spike", "illiquid_market_risk", "wash_trading", "dormant_profitable"}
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
