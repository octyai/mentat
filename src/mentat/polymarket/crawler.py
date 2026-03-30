# Leader discovery crawler: orchestrates data collection, scoring, and output.
#
# Entry point: run_crawler() for single cycle, or `python -m mentat.polymarket.crawler`
# for CLI invocation (systemd timer / cron).

from __future__ import annotations

import datetime
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mentat.polymarket.crawler_config import CrawlerConfig
from mentat.polymarket.crawler_output import CrawlerPublisher
from mentat.polymarket.data_api import (
    ClosedConditionEntry,
    ClosedPositionEntry,
    LeaderboardEntry,
    PolymarketDataApi,
    TradeEntry,
    WalletProfile,
    collapse_closed_positions_by_condition,
)
from mentat.polymarket.drawdown import (
    DrawdownMetrics,
    build_equity_curve,
    compute_drawdown_metrics,
)
from mentat.polymarket.red_flags import (
    RedFlagResult,
    detect_red_flags,
    summarize_red_flags,
)

logger = logging.getLogger(__name__)


def _append_jsonl(path_str: str, record: dict[str, Any]) -> None:
    if not path_str:
        return
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def _write_json(path_str: str, payload: Any) -> None:
    if not path_str:
        return
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _closed_scoring_units(profile: WalletProfile) -> list[ClosedConditionEntry]:
    """Return condition-net closed-position units for scoring analytics."""
    return profile.closed_conditions or collapse_closed_positions_by_condition(profile.closed_positions)


@dataclass
class ScoredCandidate:
    """Fully scored leader candidate ready for output."""

    wallet: str
    handle: str
    pnl_usd: float
    win_rate: float
    total_trades: int
    active_positions: int
    track_record_months: float
    drawdown: DrawdownMetrics
    niche_focus: str
    crypto_weight_pct: float
    strategy_family: str
    quality_score: float
    quality_grade: str
    recommendation: str
    temporal_classification: str
    copy_survivability_at_5: float
    red_flags: RedFlagResult
    first_trade_ts_ms: int
    last_trade_ts_ms: int
    median_market_liquidity_usd: float
    spread_bot_suspect: bool
    ranking_score: float = 0.0
    trades_per_day: float = 0.0
    discovery_source: str = "leaderboard"
    row_win_rate: float = 0.0
    condition_win_rate: float = 0.0
    closed_position_row_count: int = 0
    closed_condition_count: int = 0
    multi_condition_count: int = 0
    mixed_sign_condition_count: int = 0
    both_positive_condition_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "wallet": self.wallet,
            "handle": self.handle,
            "pnl_usd": round(self.pnl_usd, 2),
            "win_rate": round(self.win_rate, 4),
            "row_win_rate": round(self.row_win_rate, 4),
            "condition_win_rate": round(self.condition_win_rate, 4),
            "total_trades": self.total_trades,
            "active_positions": self.active_positions,
            "track_record_months": round(self.track_record_months, 1),
            "drawdown_quality": self.drawdown.classification,
            "max_drawdown_pct": round(self.drawdown.max_drawdown_pct, 4),
            "recovery_factor": round(self.drawdown.recovery_factor, 2),
            "calmar_ratio": round(self.drawdown.calmar_ratio, 2),
            "niche_focus": self.niche_focus,
            "crypto_weight_pct": round(self.crypto_weight_pct, 4),
            "strategy_family": self.strategy_family,
            "quality_grade": self.quality_grade,
            "quality_score": round(self.quality_score, 1),
            "ranking_score": round(self.ranking_score, 1),
            "recommendation": self.recommendation,
            "temporal_classification": self.temporal_classification,
            "copy_survivability_at_5": round(self.copy_survivability_at_5, 4),
            "trades_per_day": round(self.trades_per_day, 2),
            "red_flags": self.red_flags.flags,
            "status": self.red_flags.status,
            "first_trade_ts_ms": self.first_trade_ts_ms if self.first_trade_ts_ms > 0 else None,
            "last_trade_ts_ms": self.last_trade_ts_ms if self.last_trade_ts_ms > 0 else None,
            "median_market_liquidity_usd": round(self.median_market_liquidity_usd, 2),
            "spread_bot_suspect": self.spread_bot_suspect,
            "discovery_source": self.discovery_source,
            "closed_position_row_count": self.closed_position_row_count,
            "closed_condition_count": self.closed_condition_count,
            "multi_condition_count": self.multi_condition_count,
            "mixed_sign_condition_count": self.mixed_sign_condition_count,
            "both_positive_condition_count": self.both_positive_condition_count,
        }


@dataclass
class CrawlerResult:
    """Full result of a crawler cycle."""

    candidates: list[ScoredCandidate] = field(default_factory=list)
    total_evaluated: int = 0
    total_passing: int = 0
    total_flagged: int = 0
    total_filtered: int = 0
    scan_duration_secs: float = 0.0
    scan_source: str = "leaderboard"
    red_flag_summary: dict[str, int] = field(default_factory=dict)


def run_crawler(cfg: CrawlerConfig | None = None) -> CrawlerResult:
    """Execute one full crawler cycle.

    1. Crawl leaderboard for seed wallets
    2. Crawl market holders for additional seeds (if enabled)
    3. Dedup and filter to max_candidates_per_cycle
    4. Fetch full profile for each candidate
    5. Score: drawdown, quality, temporal, red flags
    6. Rank by quality score
    7. Return sorted results
    """
    if cfg is None:
        cfg = CrawlerConfig.from_env()

    start_time = time.monotonic()
    api = PolymarketDataApi(
        data_api_url=cfg.data_api_base_url,
        clob_api_url=cfg.clob_api_base_url,
        gamma_api_url=cfg.gamma_api_base_url,
        rate_limit_rps=cfg.rate_limit_rps,
        timeout=cfg.timeout_secs,
    )

    # ── Phase 1: Seed collection ──────────────────────────────────────

    seeds: dict[str, LeaderboardEntry] = {}
    scan_sources: list[str] = []
    all_wallets: list[tuple[str, str, float, str]] = []

    if cfg.seed_universe_input_path:
        input_path = Path(cfg.seed_universe_input_path)
        if not input_path.exists():
            raise FileNotFoundError(f"seed universe input not found: {input_path}")
        with input_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                wallet = str(record.get("wallet", "")).strip()
                if not wallet:
                    continue
                all_wallets.append((
                    wallet,
                    str(record.get("handle", "")).strip(),
                    float(record.get("pnl_hint_usd", 0.0) or 0.0),
                    str(record.get("source", "seed_universe_input")) or "seed_universe_input",
                ))
        scan_sources.append("seed_universe_input")
        logger.info("loaded seed universe input: %d wallets from %s", len(all_wallets), input_path)
    else:
        # Leaderboard crawl
        for category in cfg.leaderboard_categories:
            for period in cfg.leaderboard_time_periods:
                try:
                    entries = api.fetch_leaderboard_all(
                        category=category,
                        time_period=period,
                        limit=cfg.leaderboard_limit,
                        max_offset=cfg.leaderboard_max_offset,
                    )
                    for e in entries:
                        if e.proxy_wallet and e.proxy_wallet not in seeds:
                            seeds[e.proxy_wallet] = e
                except Exception as exc:
                    logger.warning(
                        "leaderboard crawl failed: category=%s period=%s err=%s",
                        category, period, exc,
                    )
        scan_sources.append("leaderboard")
        logger.info("leaderboard seeds: %d unique wallets", len(seeds))

        # Holders scan (parallelized — fetch holders for multiple markets concurrently)
        holder_wallets: set[str] = set()
        if cfg.holders_scan_enabled:
            try:
                from concurrent.futures import ThreadPoolExecutor, as_completed

                crypto_markets = api.fetch_active_crypto_markets(limit=50)
                condition_ids = [
                    m.get("condition_id", m.get("conditionId", ""))
                    for m in crypto_markets
                ]
                condition_ids = [cid for cid in condition_ids if cid]

                def _fetch_holders(cid: str) -> list:
                    try:
                        return api.fetch_holders(cid, limit=cfg.holders_top_n)
                    except Exception as exc:
                        logger.debug("holders fetch failed for %s: %s", cid, exc)
                        return []

                with ThreadPoolExecutor(max_workers=8) as pool:
                    futures = {pool.submit(_fetch_holders, cid): cid for cid in condition_ids}
                    for future in as_completed(futures):
                        for h in future.result():
                            if h.wallet and h.wallet not in seeds:
                                holder_wallets.add(h.wallet)

                scan_sources.append("holders")
                logger.info("holder scan: %d new wallets from %d markets", len(holder_wallets), len(crypto_markets))
            except Exception as exc:
                logger.warning("holder scan failed: %s", exc)

        # Merge seeds: leaderboard wallets first (they have PnL data), then holder wallets
        # Tuple: (wallet, handle, pnl_hint, source)
        for wallet, entry in seeds.items():
            all_wallets.append((wallet, entry.user_name, entry.pnl, "leaderboard"))
        for wallet in holder_wallets:
            all_wallets.append((wallet, "", 0.0, "holders"))

    # Pre-filter: discard seeds clearly outside the target PnL window.
    # Leaderboard PnL (display metric) is a rough proxy — we use a generous
    # 2x ceiling multiplier because sum(closed_positions.realized_pnl) often
    # differs from the display value. Holder wallets (pnl_hint=0) always pass.
    pre_filter_count = len(all_wallets)
    pnl_ceiling_prefilter = cfg.pnl_max_usd * 2
    all_wallets = [
        (w, h, pnl, src)
        for w, h, pnl, src in all_wallets
        if pnl == 0.0 or (pnl >= cfg.pnl_min_usd and pnl <= pnl_ceiling_prefilter)
    ]
    logger.info(
        "pre-filter: %d → %d seeds (removed %d outside PnL window)",
        pre_filter_count, len(all_wallets),
        pre_filter_count - len(all_wallets),
    )

    # Upstream spread bot heuristic: the leaderboard API doesn't expose win rate
    # or trade count, so we use a volume/PnL ratio proxy. Spread bots have extremely
    # high volume relative to PnL (many tiny round-trips). Filter if vol/pnl > 500.
    spread_bot_filtered = 0
    clean_wallets: list[tuple[str, str, float, str]] = []
    spread_prefilter_max = cfg.spread_bot_vol_pnl_prefilter_max
    for w, h, pnl, src in all_wallets:
        entry = seeds.get(w)
        if spread_prefilter_max > 0 and entry is not None and entry.pnl > 0 and entry.vol > 0:
            vol_pnl_ratio = entry.vol / entry.pnl
            if vol_pnl_ratio > spread_prefilter_max:
                spread_bot_filtered += 1
                continue
        clean_wallets.append((w, h, pnl, src))
    if spread_bot_filtered > 0:
        logger.info(
            "spread bot pre-filter: removed %d suspected bots (vol/pnl > %.1f)",
            spread_bot_filtered,
            spread_prefilter_max,
        )
    all_wallets = clean_wallets

    if cfg.seed_universe_path:
        for idx, (wallet, handle, pnl, source) in enumerate(all_wallets):
            _append_jsonl(
                cfg.seed_universe_path,
                {
                    "seed_index": idx,
                    "wallet": wallet,
                    "handle": handle,
                    "pnl_hint_usd": pnl,
                    "source": source,
                },
            )

    # Shuffle seeds for diverse sampling across PnL tiers.
    # Deterministic per-hour seed so re-runs within the same hour are stable,
    # with an optional fixed override for resumable sliced crawls.
    import random as _random
    hour_seed = cfg.fixed_hour_seed or (int(time.time()) // 3600)
    rng = _random.Random(hour_seed)
    rng.shuffle(all_wallets)
    slice_start = max(0, cfg.seed_slice_start)
    slice_end = slice_start + cfg.max_candidates_per_cycle
    all_wallets = all_wallets[slice_start:slice_end]
    if cfg.selected_seed_slice_path:
        for idx, (wallet, handle, pnl, source) in enumerate(all_wallets, start=slice_start):
            _append_jsonl(
                cfg.selected_seed_slice_path,
                {
                    "slice_index": idx,
                    "hour_seed": hour_seed,
                    "wallet": wallet,
                    "handle": handle,
                    "pnl_hint_usd": pnl,
                    "source": source,
                },
            )
    logger.info("total seeds to evaluate: %d (slice_start=%d)", len(all_wallets), slice_start)

    # ── Phase 2: Profile + Score each candidate (parallelized) ────────

    now_secs = int(time.time())
    run_id = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    scored: list[ScoredCandidate] = []
    flag_results: list[RedFlagResult] = []

    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Workers are I/O-bound (HTTP), so we can use more threads than cores.
    # 12 workers × ~4 concurrent HTTP calls each = ~48 in-flight requests,
    # well within Polymarket's 100 req/s limit at our 10 rps rate.
    max_workers = min(12, len(all_wallets))

    seed_lookup = {
        wallet: {
            "handle": handle,
            "source": source,
            "slice_index": idx,
            "hour_seed": hour_seed,
        }
        for idx, (wallet, handle, _, source) in enumerate(all_wallets, start=slice_start)
    }

    def _eval_wallet(wallet: str, handle: str, source: str) -> dict[str, Any]:
        try:
            sc = _evaluate_candidate(api, cfg, wallet, handle, now_secs)
            if sc is not None:
                sc.discovery_source = source
            return {"wallet": wallet, "candidate": sc, "error": None}
        except Exception as exc:
            logger.warning("candidate evaluation failed: wallet=%s err=%s", wallet[:12], exc)
            return {"wallet": wallet, "candidate": None, "error": str(exc)}

    if max_workers > 0:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(_eval_wallet, w, h, src): w
                for w, h, _, src in all_wallets
            }
            for i, future in enumerate(as_completed(futures), 1):
                outcome = future.result()
                wallet = outcome["wallet"]
                candidate = outcome["candidate"]
                error = outcome["error"]
                meta = seed_lookup.get(wallet, {})
                if cfg.checked_wallets_path:
                    _append_jsonl(
                        cfg.checked_wallets_path,
                        {
                            "run_id": run_id,
                            "wallet": wallet,
                            "handle": meta.get("handle", ""),
                            "source": meta.get("source", ""),
                            "slice_index": meta.get("slice_index"),
                            "hour_seed": meta.get("hour_seed"),
                            "status": "candidate" if candidate is not None else ("error" if error else "checked"),
                            "error": error,
                        },
                    )
                if candidate is not None:
                    flag_results.append(candidate.red_flags)
                    scored.append(candidate)
                    if cfg.candidate_stream_path:
                        record = candidate.to_dict()
                        record.update({
                            "run_id": run_id,
                            "slice_index": meta.get("slice_index"),
                            "hour_seed": meta.get("hour_seed"),
                        })
                        _append_jsonl(cfg.candidate_stream_path, record)
                if i % 25 == 0:
                    logger.info("evaluated %d/%d wallets (%d passing so far)", i, len(all_wallets), len(scored))

    # ── Phase 3: Rank and summarize ───────────────────────────────────

    scored.sort(key=lambda c: c.ranking_score, reverse=True)

    passing = [c for c in scored if c.red_flags.status == "passing"]
    flagged = [c for c in scored if c.red_flags.status == "flagged"]
    filtered_count = len(scored) - len(passing) - len(flagged)

    elapsed = time.monotonic() - start_time

    result = CrawlerResult(
        candidates=scored,
        total_evaluated=len(all_wallets),
        total_passing=len(passing),
        total_flagged=len(flagged),
        total_filtered=filtered_count,
        scan_duration_secs=round(elapsed, 1),
        scan_source="+".join(scan_sources),
        red_flag_summary=summarize_red_flags(flag_results),
    )

    if cfg.final_snapshot_path:
        _write_json(
            cfg.final_snapshot_path,
            {
                "meta": {
                    "run_id": run_id,
                    "hour_seed": hour_seed,
                    "slice_start": slice_start,
                    "scan_source": result.scan_source,
                    "total_evaluated": result.total_evaluated,
                    "total_passing": result.total_passing,
                    "total_flagged": result.total_flagged,
                    "total_filtered": result.total_filtered,
                    "scan_duration_secs": result.scan_duration_secs,
                },
                "candidates": [candidate.to_dict() for candidate in scored],
            },
        )

    logger.info(
        "crawler cycle complete: evaluated=%d passing=%d flagged=%d filtered=%d duration=%.1fs",
        result.total_evaluated, result.total_passing, result.total_flagged,
        result.total_filtered, result.scan_duration_secs,
    )
    return result


def publish_result(result: CrawlerResult, cfg: CrawlerConfig | None = None) -> bool:
    """Publish crawler results to Dragonfly. Returns True if published."""
    if cfg is None:
        cfg = CrawlerConfig.from_env()

    publisher = CrawlerPublisher(
        candidates_key=cfg.dragonfly_candidates_key,
        pipeline_key=cfg.dragonfly_pipeline_key,
        update_channel=cfg.dragonfly_update_channel,
        ttl_secs=cfg.dragonfly_ttl_secs,
    )

    if not publisher.connected:
        logger.warning("Dragonfly not available; results not published")
        return False

    candidates_json = [c.to_dict() for c in result.candidates]

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    next_scan_iso = (
        datetime.datetime.now(datetime.timezone.utc)
        + datetime.timedelta(seconds=3600)
    ).isoformat()

    pipeline_status = {
        "status": "idle",
        "last_scan_at": now_iso,
        "scan_duration_secs": result.scan_duration_secs,
        "candidates_evaluated": result.total_evaluated,
        "candidates_passing": result.total_passing,
        "candidates_flagged": result.total_flagged,
        "candidates_filtered": result.total_filtered,
        "scan_source": result.scan_source,
        "next_scan_at": next_scan_iso,
        "red_flag_summary": result.red_flag_summary,
        "criteria": {
            "pnl_min_usd": cfg.pnl_min_usd,
            "pnl_max_usd": cfg.pnl_max_usd,
            "win_rate_min": cfg.win_rate_min,
            "min_trades": cfg.min_trades,
            "min_active_positions": cfg.min_active_positions,
            "min_track_record_months": cfg.min_track_record_months,
            "niche": cfg.niche,
        },
    }

    publisher.publish_all(candidates_json, pipeline_status)
    publisher.close()
    return True


# ── Candidate evaluation ──────────────────────────────────────────────


def _evaluate_candidate(
    api: PolymarketDataApi,
    cfg: CrawlerConfig,
    wallet: str,
    handle: str,
    now_secs: int,
) -> ScoredCandidate | None:
    """Fetch profile, compute all scores, return ScoredCandidate or None if gated.

    Gate philosophy:
    - Hard gates: skip entirely (can't compute meaningful metrics)
    - Soft gates: let through to scoring; the quality score + red flags handle nuance
    """
    profile = api.fetch_wallet_profile(wallet, handle=handle)

    # ── Hard gates (data insufficiency — can't score) ──────────────────

    closed_units = _closed_scoring_units(profile)
    if len(closed_units) < 3:
        logger.debug(
            "skip %s: too few closed conditions (%d units from %d rows)",
            wallet[:12],
            len(closed_units),
            len(profile.closed_positions),
        )
        return None

    # Compute basic metrics from condition-net closed positions. Raw
    # /closed-positions rows are not always standalone outcomes because merge
    # and redeem flows can distribute realized PnL across complementary legs.
    row_wins = sum(1 for p in profile.closed_positions if p.realized_pnl > 0)
    row_losses = sum(1 for p in profile.closed_positions if p.realized_pnl < 0)
    row_total_resolved = row_wins + row_losses
    row_win_rate = row_wins / row_total_resolved if row_total_resolved > 0 else 0.0

    wins = sum(1 for c in closed_units if c.net_realized_pnl > 0)
    losses = sum(1 for c in closed_units if c.net_realized_pnl < 0)
    total_resolved = wins + losses
    win_rate = wins / total_resolved if total_resolved > 0 else 0.0
    total_pnl = sum(c.net_realized_pnl for c in closed_units)

    # Must be net-positive (negative PnL = not a leader)
    if total_pnl < cfg.pnl_min_usd:
        logger.debug("skip %s: pnl=%.0f below minimum $%.0f", wallet[:12], total_pnl, cfg.pnl_min_usd)
        return None

    # Must have enough trades for statistical significance
    if len(profile.trades) < cfg.min_trades:
        logger.debug("skip %s: trades=%d below threshold", wallet[:12], len(profile.trades))
        return None

    # Track record: time between first and last trade
    trade_timestamps = [t.timestamp for t in profile.trades if t.timestamp > 0]
    if not trade_timestamps:
        return None
    first_ts = min(trade_timestamps)
    last_ts = max(trade_timestamps)
    # Normalize seconds vs milliseconds
    if first_ts > 1_000_000_000_000:
        first_ts = first_ts // 1000
    if last_ts > 1_000_000_000_000:
        last_ts = last_ts // 1000
    track_record_months = (last_ts - first_ts) / (30 * 86400)
    if track_record_months < cfg.min_track_record_months:
        logger.debug("skip %s: track_record=%.1fmo below threshold", wallet[:12], track_record_months)
        return None

    # ── Soft constraints (score penalty, not gate) ─────────────────────
    # Win rate, PnL ceiling, active positions, niche weight — these all
    # feed into the quality score and red flag system rather than hard-gating.
    # A 55% WR trader with massive edge per trade is still valuable.
    # A $2M PnL whale might be worth monitoring even if not ideal for copy.

    # ── Niche analysis ────────────────────────────────────────────────

    crypto_weight, niche_focus = _compute_niche(profile)

    # ── Drawdown analysis ─────────────────────────────────────────────

    closed_dicts = [
        {
            "realized_pnl": c.net_realized_pnl,
            "timestamp": c.closed_at,
        }
        for c in closed_units
    ]
    pnl_values, ts_values = build_equity_curve(closed_dicts)
    drawdown = compute_drawdown_metrics(pnl_values, ts_values)

    # ── Red flag detection ────────────────────────────────────────────

    trades_per_day = len(profile.trades) / max(track_record_months * 30, 1)
    max_single_win = max((c.net_realized_pnl for c in closed_units if c.net_realized_pnl > 0), default=0.0)
    red_flags = detect_red_flags(
        win_rate=win_rate,
        trades_per_day=trades_per_day,
        max_single_win_pnl=max_single_win,
        total_pnl=total_pnl,
        last_trade_ts_secs=last_ts,
        now_ts_secs=now_secs,
        max_drawdown_pct=drawdown.max_drawdown_pct,
    )

    # ── Scoring ───────────────────────────────────────────────────────

    # Strategy classification (simplified without full ML — use heuristic)
    strategy_family = _classify_strategy_heuristic(profile)

    # Temporal arb (simplified without full trade DataFrame)
    temporal_class, survivability_5 = _temporal_arb_simplified(profile)

    # Composite quality score
    last_trade_age_days = max(0.0, (now_secs - last_ts) / 86400.0)
    quality_score = _compute_quality_score(
        win_rate=win_rate,
        drawdown=drawdown,
        crypto_weight=crypto_weight,
        trades_per_day=trades_per_day,
        total_pnl=total_pnl,
        track_record_months=track_record_months,
        temporal_class=temporal_class,
        survivability_5=survivability_5,
        red_flag_penalty=red_flags.score_penalty,
        last_trade_age_days=last_trade_age_days,
        high_trades_per_day_threshold=cfg.high_trades_per_day_threshold,
        high_trades_per_day_penalty=cfg.high_trades_per_day_penalty,
        low_trades_per_day_threshold=cfg.low_trades_per_day_threshold,
        low_trades_per_day_penalty=cfg.low_trades_per_day_penalty,
        niche_score_mode=cfg.niche_score_mode,
    )

    quality_grade = _grade(quality_score)
    recommendation = _recommend(quality_score, temporal_class)
    ranking_score = _compute_ranking_score(
        cfg=cfg,
        quality_score=quality_score,
        trades_per_day=trades_per_day,
        crypto_weight=crypto_weight,
        total_trades=len(profile.trades),
        total_pnl=total_pnl,
        red_flag_penalty=red_flags.score_penalty,
    )

    spread_bot = "spread_bot_activity" in red_flags.flags

    return ScoredCandidate(
        wallet=wallet,
        handle=handle or profile.handle,
        pnl_usd=total_pnl,
        win_rate=win_rate,
        row_win_rate=row_win_rate,
        condition_win_rate=win_rate,
        closed_position_row_count=len(profile.closed_positions),
        closed_condition_count=len(closed_units),
        multi_condition_count=sum(1 for unit in closed_units if unit.row_count > 1),
        mixed_sign_condition_count=sum(1 for unit in closed_units if unit.mixed_sign),
        both_positive_condition_count=sum(1 for unit in closed_units if unit.both_positive),
        total_trades=len(profile.trades),
        active_positions=profile.active_position_count,
        track_record_months=track_record_months,
        drawdown=drawdown,
        niche_focus=niche_focus,
        crypto_weight_pct=crypto_weight,
        strategy_family=strategy_family,
        quality_score=quality_score,
        ranking_score=ranking_score,
        quality_grade=quality_grade,
        recommendation=recommendation,
        temporal_classification=temporal_class,
        copy_survivability_at_5=survivability_5,
        trades_per_day=trades_per_day,
        red_flags=red_flags,
        first_trade_ts_ms=first_ts * 1000,
        last_trade_ts_ms=last_ts * 1000,
        median_market_liquidity_usd=0.0,  # placeholder — proper market depth in Phase 2
        spread_bot_suspect=spread_bot,
    )


# ── Scoring helpers ───────────────────────────────────────────────────

CRYPTO_KEYWORDS = {"btc", "bitcoin", "eth", "ethereum", "sol", "solana", "xrp", "crypto", "doge", "bnb", "avax"}


def _compute_niche(profile: WalletProfile) -> tuple[float, str]:
    """Compute crypto weight and dominant niche from position titles."""
    if not profile.positions and not profile.closed_positions:
        return 0.0, "unknown"

    all_titles: list[str] = []
    for p in profile.positions:
        all_titles.append(p.title.lower())
    for p in profile.closed_positions:
        all_titles.append(p.title.lower())

    if not all_titles:
        return 0.0, "unknown"

    crypto_count = sum(1 for t in all_titles if any(kw in t for kw in CRYPTO_KEYWORDS))
    crypto_weight = crypto_count / len(all_titles)

    if crypto_weight >= 0.5:
        return crypto_weight, "crypto"
    return crypto_weight, "mixed"


def _classify_strategy_heuristic(profile: WalletProfile) -> str:
    """Simplified strategy classification without full ML pipeline."""
    if not profile.trades:
        return "unknown"

    buy_count = sum(1 for t in profile.trades if t.side == "BUY")
    sell_count = sum(1 for t in profile.trades if t.side == "SELL")
    buy_ratio = buy_count / max(buy_count + sell_count, 1)

    # Price clustering: do they trade near 0.5 (barrier/range) or extremes (directional)?
    prices = [t.price for t in profile.trades if 0 < t.price < 1]
    if not prices:
        return "unknown"
    mean_price = sum(prices) / len(prices)
    price_std = (sum((p - mean_price) ** 2 for p in prices) / len(prices)) ** 0.5

    # Strong directional bias
    if buy_ratio > 0.75 or buy_ratio < 0.25:
        return "directional"
    # Low price variance around 0.5 → range trading
    if abs(mean_price - 0.5) < 0.15 and price_std < 0.15:
        return "barrier_range"
    # High variance → breakout
    if price_std > 0.25:
        return "breakout"
    return "mean_reversion"


def _temporal_arb_simplified(profile: WalletProfile) -> tuple[str, float]:
    """Simplified temporal arb analysis using trade data."""
    if len(profile.trades) < 10:
        return "uncertain", 0.5

    # Build a minimal DataFrame for temporal_arb
    try:
        import pandas as pd
        from mentat.polymarket.temporal_arb import copy_survivability_curve, temporal_arb_score

        records = []
        for t in profile.trades:
            if t.price > 0:
                records.append({
                    "price": t.price,
                    "side": t.side.lower(),
                    "realized_pnl": t.size * (0.5 - t.price) if t.side == "BUY" else t.size * (t.price - 0.5),
                })
        if len(records) < 5:
            return "uncertain", 0.5

        df = pd.DataFrame(records)
        delays, ev_curve = copy_survivability_curve(df, max_delay_steps=10)
        result = temporal_arb_score(delays, ev_curve)
        return result.classification, 1.0 - result.decay_at_5

    except Exception as exc:
        logger.debug("temporal arb analysis failed: %s", exc)
        return "uncertain", 0.5


def _compute_quality_score(
    *,
    win_rate: float,
    drawdown: DrawdownMetrics,
    crypto_weight: float,
    trades_per_day: float,
    total_pnl: float,
    track_record_months: float,
    temporal_class: str,
    survivability_5: float,
    red_flag_penalty: float,
    last_trade_age_days: float = 0.0,
    high_trades_per_day_threshold: float = 20.0,
    high_trades_per_day_penalty: float = 0.70,
    low_trades_per_day_threshold: float = 0.5,
    low_trades_per_day_penalty: float = 0.50,
    niche_score_mode: str = "balanced",
) -> float:
    """Composite quality score 0–100."""
    from mentat.polymarket.crawler_config import (
        WEIGHT_CONSISTENCY,
        WEIGHT_DRAWDOWN,
        WEIGHT_EDGE,
        WEIGHT_NICHE,
        WEIGHT_RECENCY,
        WEIGHT_RISK,
        WEIGHT_TEMPORAL,
    )

    # Consistency: longer track record + lower variance → higher score
    consistency = min(100.0, track_record_months * 15)  # 6.7 months → 100
    # Penalize extreme trade rates only when configured.
    if high_trades_per_day_threshold > 0 and trades_per_day > high_trades_per_day_threshold:
        consistency *= high_trades_per_day_penalty
    elif low_trades_per_day_threshold > 0 and trades_per_day < low_trades_per_day_threshold:
        consistency *= low_trades_per_day_penalty

    # Drawdown quality: inverse of max drawdown
    dd_score = max(0.0, (1.0 - drawdown.max_drawdown_pct) * 100)
    if drawdown.recovery_factor > 2:
        dd_score = min(100.0, dd_score * 1.2)

    # Edge: proxy via win_rate and PnL magnitude
    edge_score = min(100.0, (win_rate - 0.5) / 0.2 * 50 + 50) if win_rate > 0.5 else 0.0
    if total_pnl > 50_000:
        edge_score = min(100.0, edge_score * 1.1)

    # Recency: traders active in the last 30 days score higher.
    # 0 days → 100, 30 days → 50, 90+ days → 0.
    if last_trade_age_days <= 0:
        recency_score = 100.0
    elif last_trade_age_days <= 30:
        recency_score = 100.0 - (last_trade_age_days / 30.0) * 50.0
    elif last_trade_age_days <= 90:
        recency_score = 50.0 - ((last_trade_age_days - 30.0) / 60.0) * 50.0
    else:
        recency_score = 0.0

    # Temporal robustness
    if temporal_class == "robust":
        temporal_score = 90.0
    elif temporal_class == "copyable":
        temporal_score = 60.0 + survivability_5 * 30
    elif temporal_class == "latency_arb":
        temporal_score = 10.0
    else:
        temporal_score = 40.0

    # Niche focus: default is balanced diversification, but bot-hunt mode should
    # reward crypto specialization because split bot leaves are often highly niche.
    if niche_score_mode == "specialized":
        niche_score = min(100.0, max(0.0, crypto_weight * 100.0))
    else:
        niche_score = min(100.0, (1.0 - abs(crypto_weight - 0.5)) * 100)

    # Risk profile: payoff proxy
    risk_score = min(100.0, max(0.0, (win_rate * 100 - 30)))

    # Weighted composite
    composite = (
        WEIGHT_CONSISTENCY * consistency
        + WEIGHT_DRAWDOWN * dd_score
        + WEIGHT_EDGE * edge_score
        + WEIGHT_RECENCY * recency_score
        + WEIGHT_TEMPORAL * temporal_score
        + WEIGHT_NICHE * niche_score
        + WEIGHT_RISK * risk_score
    )

    # Apply red flag penalty
    composite *= red_flag_penalty

    return round(max(0.0, min(100.0, composite)), 1)


def _compute_ranking_score(
    *,
    cfg: CrawlerConfig,
    quality_score: float,
    trades_per_day: float,
    crypto_weight: float,
    total_trades: int,
    total_pnl: float,
    red_flag_penalty: float,
) -> float:
    """Return the candidate ranking score used for final ordering."""
    if cfg.sort_mode != "bot_hunt":
        return round(quality_score, 1)

    freq_score = min(100.0, trades_per_day * 2.0)
    volume_score = min(100.0, (total_trades / max(cfg.min_trades, 1)) * 40.0)
    crypto_score = min(100.0, crypto_weight * 100.0)
    pnl_score = min(100.0, (max(total_pnl, 0.0) / max(cfg.pnl_min_usd, 1.0)) * 10.0)

    ranking = (
        0.35 * quality_score
        + 0.30 * freq_score
        + 0.20 * crypto_score
        + 0.10 * volume_score
        + 0.05 * pnl_score
    ) * red_flag_penalty
    return round(max(0.0, min(100.0, ranking)), 1)


def _grade(score: float) -> str:
    if score >= 80:
        return "A"
    if score >= 65:
        return "B"
    if score >= 50:
        return "C"
    if score >= 35:
        return "D"
    return "F"


def _recommend(score: float, temporal_class: str) -> str:
    if score >= 70 and temporal_class != "latency_arb":
        return "strong_copy"
    if score >= 50 and temporal_class != "latency_arb":
        return "copy"
    if score >= 35:
        return "monitor"
    return "avoid"


# ── CLI entry point ───────────────────────────────────────────────────


def main() -> int:
    """CLI entry point for the crawler."""
    import argparse

    from mentat.log_config import configure_logging

    parser = argparse.ArgumentParser(description="Polymarket leader discovery crawler")
    parser.add_argument("--dry-run", action="store_true", help="Run without publishing to Dragonfly")
    parser.add_argument("--max-candidates", type=int, default=None, help="Override max candidates per cycle")
    parser.add_argument("--categories", type=str, default=None, help="Comma-separated categories (CRYPTO,OVERALL)")
    args = parser.parse_args()

    configure_logging()

    cfg = CrawlerConfig.from_env()
    if args.max_candidates is not None:
        cfg.max_candidates_per_cycle = args.max_candidates
    if args.categories is not None:
        cfg.leaderboard_categories = [c.strip() for c in args.categories.split(",")]

    logger.info(
        "starting crawler cycle: categories=%s max=%d sort_mode=%s niche_mode=%s",
        cfg.leaderboard_categories,
        cfg.max_candidates_per_cycle,
        cfg.sort_mode,
        cfg.niche_score_mode,
    )

    result = run_crawler(cfg)

    logger.info(
        "results: %d candidates (passing=%d, flagged=%d, filtered=%d) in %.1fs",
        len(result.candidates), result.total_passing, result.total_flagged,
        result.total_filtered, result.scan_duration_secs,
    )

    # Print top 10 to stdout
    for i, c in enumerate(result.candidates[:10]):
        logger.info(
            "  #%d %s (%s) pnl=$%.0f wr=%.0f%% grade=%s rec=%s flags=%s",
            i + 1, c.wallet[:12], c.handle or "—",
            c.pnl_usd, c.win_rate * 100, c.quality_grade,
            c.recommendation, c.red_flags.flags or "none",
        )

    if not args.dry_run:
        publish_result(result, cfg)
        logger.info("results published to Dragonfly")
    else:
        logger.info("dry run — results NOT published")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
