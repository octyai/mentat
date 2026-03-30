# Crawler configuration: thresholds, categories, intervals, rate limits.

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Gate thresholds — relaxed for discovery (watched), strict for selection.
# Crank's watched_defaults: PnL $1k-$2M, WR >50%, 10 trades, 0 active pos.
# Crank's selected_defaults: PnL $15k-$400k, WR >60%, 20 trades, 1 active pos.
# The crawler uses the relaxed thresholds for seeding; crank gates handle selection.
DEFAULT_PNL_MIN_USD = 1_000.0
DEFAULT_PNL_MAX_USD = 2_000_000.0
DEFAULT_WIN_RATE_MIN = 0.50
DEFAULT_MIN_TRADES = 10
DEFAULT_MIN_ACTIVE_POSITIONS = 0
DEFAULT_MIN_TRACK_RECORD_MONTHS = 1
DEFAULT_NICHE = "mixed"
DEFAULT_CRYPTO_WEIGHT_MIN = 0.0  # No crypto-only gate — diversified traders welcome
DEFAULT_MEDIAN_LIQUIDITY_MIN_USD = 50_000.0
DEFAULT_ONE_HIT_WONDER_THRESHOLD = 0.60
DEFAULT_SPREAD_BOT_VOL_PNL_PREFILTER_MAX = 500.0  # 0 disables prefilter entirely
DEFAULT_HIGH_TRADES_PER_DAY_THRESHOLD = 20.0
DEFAULT_HIGH_TRADES_PER_DAY_PENALTY = 0.70
DEFAULT_LOW_TRADES_PER_DAY_THRESHOLD = 0.5
DEFAULT_LOW_TRADES_PER_DAY_PENALTY = 0.50
DEFAULT_NICHE_SCORE_MODE = "balanced"  # balanced|specialized
DEFAULT_SORT_MODE = "quality"  # quality|bot_hunt

# Red flag thresholds
SPREAD_BOT_WIN_RATE = 0.99
SPREAD_BOT_TRADES_PER_DAY = 50
VOLATILE_DRAWDOWN_THRESHOLD = 0.40
INACTIVE_DAYS = 14

# Scoring weights (must match leader_quality.py composite)
WEIGHT_CONSISTENCY = 0.25
WEIGHT_DRAWDOWN = 0.20
WEIGHT_EDGE = 0.15
WEIGHT_RECENCY = 0.15
WEIGHT_TEMPORAL = 0.10
WEIGHT_NICHE = 0.10
WEIGHT_RISK = 0.05

# Drawdown classification thresholds
DD_CLEAN_MAX = 0.20
DD_CLEAN_RECOVERY = 3.0
DD_CLEAN_VOL = 0.15
DD_MODERATE_MAX = 0.35
DD_MODERATE_RECOVERY = 1.5


@dataclass
class CrawlerConfig:
    """Configuration for the leader discovery crawler."""

    # Data API
    data_api_base_url: str = "https://data-api.polymarket.com"
    clob_api_base_url: str = "https://clob.polymarket.com"
    gamma_api_base_url: str = "https://gamma-api.polymarket.com"

    # Rate limiting (Data API allows ~100 req/sec; we stay conservative)
    rate_limit_rps: float = 10.0
    timeout_secs: float = 30.0

    # Crawl scope
    leaderboard_categories: list[str] = field(
        default_factory=lambda: ["CRYPTO", "OVERALL", "POLITICS", "SPORTS", "FINANCE"]
    )
    leaderboard_time_periods: list[str] = field(
        default_factory=lambda: ["WEEK", "MONTH", "ALL"]
    )
    leaderboard_limit: int = 100
    leaderboard_max_offset: int = 2000
    holders_scan_enabled: bool = True
    holders_top_n: int = 100
    max_candidates_per_cycle: int = 200

    # Gate thresholds
    pnl_min_usd: float = DEFAULT_PNL_MIN_USD
    pnl_max_usd: float = DEFAULT_PNL_MAX_USD
    win_rate_min: float = DEFAULT_WIN_RATE_MIN
    min_trades: int = DEFAULT_MIN_TRADES
    min_active_positions: int = DEFAULT_MIN_ACTIVE_POSITIONS
    min_track_record_months: float = DEFAULT_MIN_TRACK_RECORD_MONTHS
    niche: str = DEFAULT_NICHE
    crypto_weight_min: float = DEFAULT_CRYPTO_WEIGHT_MIN
    median_liquidity_min_usd: float = DEFAULT_MEDIAN_LIQUIDITY_MIN_USD
    one_hit_wonder_threshold: float = DEFAULT_ONE_HIT_WONDER_THRESHOLD

    # Optional local artifact outputs (disabled by default). These are useful
    # for resumable or slice-based crawls, but callers must opt in explicitly
    # so runtime artifacts do not dirty the live checkout by default.
    candidate_stream_path: str = ""
    final_snapshot_path: str = ""
    checked_wallets_path: str = ""
    seed_universe_path: str = ""
    seed_universe_input_path: str = ""
    selected_seed_slice_path: str = ""
    seed_slice_start: int = 0
    fixed_hour_seed: int = 0

    # Optional scoring / ranking knobs
    spread_bot_vol_pnl_prefilter_max: float = DEFAULT_SPREAD_BOT_VOL_PNL_PREFILTER_MAX
    high_trades_per_day_threshold: float = DEFAULT_HIGH_TRADES_PER_DAY_THRESHOLD
    high_trades_per_day_penalty: float = DEFAULT_HIGH_TRADES_PER_DAY_PENALTY
    low_trades_per_day_threshold: float = DEFAULT_LOW_TRADES_PER_DAY_THRESHOLD
    low_trades_per_day_penalty: float = DEFAULT_LOW_TRADES_PER_DAY_PENALTY
    niche_score_mode: str = DEFAULT_NICHE_SCORE_MODE
    sort_mode: str = DEFAULT_SORT_MODE

    # Dragonfly output
    dragonfly_candidates_key: str = "crank:crawler:candidates"
    dragonfly_pipeline_key: str = "crank:crawler:pipeline_status"
    dragonfly_update_channel: str = "crank:crawler:updated"
    dragonfly_trigger_channel: str = "crank:crawler:trigger_scan"
    dragonfly_ttl_secs: int = 7200

    @classmethod
    def from_env(cls) -> CrawlerConfig:
        """Load config from environment variables."""

        def _float(key: str, default: float) -> float:
            val = os.environ.get(key)
            if val is None:
                return default
            try:
                return float(val)
            except ValueError:
                logger.warning("invalid float for %s=%r, using default %s", key, val, default)
                return default

        def _int(key: str, default: int) -> int:
            val = os.environ.get(key)
            if val is None:
                return default
            try:
                return int(val)
            except ValueError:
                logger.warning("invalid int for %s=%r, using default %s", key, val, default)
                return default

        def _csv(key: str, default: list[str]) -> list[str]:
            val = os.environ.get(key)
            if not val:
                return default
            return [v.strip() for v in val.split(",") if v.strip()]

        def _str(key: str, default: str) -> str:
            val = os.environ.get(key)
            return val.strip() if val and val.strip() else default

        def _liquidity_or_none(key: str, default: float) -> float:
            val = os.environ.get(key)
            if val is None:
                return default
            try:
                return float(val)
            except ValueError:
                logger.warning("invalid float for %s=%r, using default %s", key, val, default)
                return default

        cfg = cls(
            data_api_base_url=os.environ.get(
                "MENTAT_POLYMARKET_DATA_API_URL", cls.data_api_base_url
            ),
            clob_api_base_url=os.environ.get(
                "MENTAT_POLYMARKET_CLOB_API_URL", cls.clob_api_base_url
            ),
            gamma_api_base_url=os.environ.get(
                "MENTAT_POLYMARKET_GAMMA_API_URL", cls.gamma_api_base_url
            ),
            rate_limit_rps=_float("MENTAT_CRAWLER_RATE_LIMIT_RPS", 10.0),
            timeout_secs=_float("MENTAT_CRAWLER_TIMEOUT_SECS", 30.0),
            leaderboard_categories=_csv(
                "MENTAT_CRAWLER_CATEGORIES", ["CRYPTO", "OVERALL", "POLITICS", "SPORTS", "FINANCE"]
            ),
            leaderboard_time_periods=_csv(
                "MENTAT_CRAWLER_TIME_PERIODS", ["WEEK", "MONTH", "ALL"]
            ),
            leaderboard_limit=_int("MENTAT_CRAWLER_LEADERBOARD_LIMIT", 50),
            leaderboard_max_offset=_int("MENTAT_CRAWLER_LEADERBOARD_MAX_OFFSET", 1000),
            holders_scan_enabled=os.environ.get("MENTAT_CRAWLER_HOLDERS_SCAN", "1") in ("1", "true", "yes"),
            holders_top_n=_int("MENTAT_CRAWLER_HOLDERS_TOP_N", 100),
            max_candidates_per_cycle=_int("MENTAT_CRAWLER_MAX_CANDIDATES", 200),
            pnl_min_usd=_float("MENTAT_CRAWLER_PNL_MIN", DEFAULT_PNL_MIN_USD),
            pnl_max_usd=_float("MENTAT_CRAWLER_PNL_MAX", DEFAULT_PNL_MAX_USD),
            win_rate_min=_float("MENTAT_CRAWLER_WIN_RATE_MIN", DEFAULT_WIN_RATE_MIN),
            min_trades=_int("MENTAT_CRAWLER_MIN_TRADES", DEFAULT_MIN_TRADES),
            min_active_positions=_int("MENTAT_CRAWLER_MIN_ACTIVE_POS", DEFAULT_MIN_ACTIVE_POSITIONS),
            min_track_record_months=_float("MENTAT_CRAWLER_MIN_TRACK_MONTHS", DEFAULT_MIN_TRACK_RECORD_MONTHS),
            niche=_str("MENTAT_CRAWLER_NICHE", DEFAULT_NICHE),
            crypto_weight_min=_float("MENTAT_CRAWLER_CRYPTO_WEIGHT_MIN", DEFAULT_CRYPTO_WEIGHT_MIN),
            median_liquidity_min_usd=_liquidity_or_none("MENTAT_CRAWLER_MEDIAN_LIQUIDITY_MIN", DEFAULT_MEDIAN_LIQUIDITY_MIN_USD),
            spread_bot_vol_pnl_prefilter_max=_float("MENTAT_CRAWLER_SPREAD_PREFILTER_VOL_PNL_MAX", DEFAULT_SPREAD_BOT_VOL_PNL_PREFILTER_MAX),
            high_trades_per_day_threshold=_float("MENTAT_CRAWLER_HIGH_TPD_THRESHOLD", DEFAULT_HIGH_TRADES_PER_DAY_THRESHOLD),
            high_trades_per_day_penalty=_float("MENTAT_CRAWLER_HIGH_TPD_PENALTY", DEFAULT_HIGH_TRADES_PER_DAY_PENALTY),
            low_trades_per_day_threshold=_float("MENTAT_CRAWLER_LOW_TPD_THRESHOLD", DEFAULT_LOW_TRADES_PER_DAY_THRESHOLD),
            low_trades_per_day_penalty=_float("MENTAT_CRAWLER_LOW_TPD_PENALTY", DEFAULT_LOW_TRADES_PER_DAY_PENALTY),
            niche_score_mode=_str("MENTAT_CRAWLER_NICHE_SCORE_MODE", DEFAULT_NICHE_SCORE_MODE),
            sort_mode=_str("MENTAT_CRAWLER_SORT_MODE", DEFAULT_SORT_MODE),
            candidate_stream_path=_str("MENTAT_CRAWLER_CANDIDATE_STREAM_PATH", ""),
            final_snapshot_path=_str("MENTAT_CRAWLER_FINAL_SNAPSHOT_PATH", ""),
            checked_wallets_path=_str("MENTAT_CRAWLER_CHECKED_WALLETS_PATH", ""),
            seed_universe_path=_str("MENTAT_CRAWLER_SEED_UNIVERSE_PATH", ""),
            seed_universe_input_path=_str("MENTAT_CRAWLER_SEED_UNIVERSE_INPUT_PATH", ""),
            selected_seed_slice_path=_str("MENTAT_CRAWLER_SELECTED_SEED_SLICE_PATH", ""),
            seed_slice_start=_int("MENTAT_CRAWLER_SEED_SLICE_START", 0),
            fixed_hour_seed=_int("MENTAT_CRAWLER_FIXED_HOUR_SEED", 0),
            dragonfly_ttl_secs=_int("MENTAT_CRAWLER_DRAGONFLY_TTL", 7200),
        )

        bot_hunt_mode = os.environ.get("MENTAT_CRAWLER_BOT_HUNT_MODE", "0") in ("1", "true", "yes")
        if bot_hunt_mode:
            # Broader recall mode for profitable crypto bot discovery. Preserve
            # explicit env overrides, but widen bot-hunt defaults so we prefer
            # over-inclusion and trim later rather than miss strong wallets.
            cfg.spread_bot_vol_pnl_prefilter_max = 0.0
            cfg.high_trades_per_day_penalty = 1.0
            cfg.low_trades_per_day_penalty = 1.0
            cfg.niche_score_mode = "specialized"
            cfg.sort_mode = "bot_hunt"
            cfg.leaderboard_categories = ["CRYPTO", "OVERALL"]
            cfg.holders_scan_enabled = True
            if "MENTAT_CRAWLER_PNL_MIN" not in os.environ:
                cfg.pnl_min_usd = 250.0
            if "MENTAT_CRAWLER_PNL_MAX" not in os.environ:
                cfg.pnl_max_usd = 10_000_000.0
            if "MENTAT_CRAWLER_WIN_RATE_MIN" not in os.environ:
                cfg.win_rate_min = 0.30
            if "MENTAT_CRAWLER_MIN_TRADES" not in os.environ:
                cfg.min_trades = 250
            if "MENTAT_CRAWLER_MIN_TRACK_MONTHS" not in os.environ:
                cfg.min_track_record_months = 0.25
            if "MENTAT_CRAWLER_NICHE" not in os.environ:
                cfg.niche = "crypto"
            if "MENTAT_CRAWLER_MEDIAN_LIQUIDITY_MIN" not in os.environ:
                cfg.median_liquidity_min_usd = 0.0
            if "MENTAT_CRAWLER_MAX_CANDIDATES" not in os.environ:
                cfg.max_candidates_per_cycle = 1500
            if "MENTAT_CRAWLER_LEADERBOARD_MAX_OFFSET" not in os.environ:
                cfg.leaderboard_max_offset = 5000
            if "MENTAT_CRAWLER_CRYPTO_WEIGHT_MIN" not in os.environ:
                cfg.crypto_weight_min = 0.60

        return cfg
